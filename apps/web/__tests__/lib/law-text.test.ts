import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest';
import {
  CACHE_CHARS_MAX,
  SERVED_CHARS_MAX,
  TEXT_TTL_MS,
  clientAddress,
  lawTextHeldForTests,
  parseLawText,
  readLawText,
  resetLawTextForTests,
} from '@/lib/law-text';

const API = 'http://api.test/api/v1';

function articlesBody(count: number, textOf: (i: number) => string = (i) => `Texto del artículo ${i}.`) {
  return {
    law_id: 'cpeum',
    total: count,
    articles: Array.from({ length: count }, (_, i) => ({ article_id: String(i + 1), kind: 'articulo', text: textOf(i + 1) })),
  };
}

/** A fetch stub that records each request's address and headers. */
function apiStub(answer: (url: string) => Response | Promise<Response>) {
  const calls: { url: string; headers: Record<string, string> }[] = [];
  const fetchImpl = vi.fn(async (input: RequestInfo | URL, init?: RequestInit) => {
    const url = String(input);
    calls.push({ url, headers: { ...(init?.headers as Record<string, string>) } });
    return answer(url);
  }) as unknown as typeof fetch;
  return { fetchImpl, calls };
}

describe('lib/law-text', () => {
  let clock = 1_000_000;
  const now = () => clock;

  beforeEach(() => {
    clock = 1_000_000;
    resetLawTextForTests();
  });
  afterEach(() => {
    resetLawTextForTests();
    vi.restoreAllMocks();
  });

  describe('parseLawText', () => {
    it('reads the articles and the law\'s own count', () => {
      const text = parseLawText({ total: 3096, articles: [{ article_id: '1', text: 'Uno.' }, { article_id: '2', text: 'Dos.' }] });
      expect(text).toEqual({
        articles: [{ article_id: '1', text: 'Uno.' }, { article_id: '2', text: 'Dos.' }],
        total: 3096,
        complete: true,
      });
    });

    it('keeps only the id and the text of each article', () => {
      const text = parseLawText(articlesBody(1));
      expect(Object.keys(text!.articles[0])).toEqual(['article_id', 'text']);
    });

    it.each([null, 'x', 7, {}, { articles: 'no' }, { articles: null }])('answers null for %j', (body) => {
      expect(parseLawText(body)).toBeNull();
    });

    it('skips a row with no id or no text and says the copy is not complete', () => {
      const text = parseLawText({ articles: [{ article_id: '1', text: 'Uno.' }, { text: 'sin id' }, { article_id: '3' }, null] });
      expect(text!.articles).toEqual([{ article_id: '1', text: 'Uno.' }]);
      expect(text!.complete).toBe(false);
    });

    it('reads where every article is when the law takes more than one page', () => {
      const ids = ['1', '153-V', 'T-1'];
      expect(parseLawText({ ...articlesBody(1), article_ids: ids })!.articleIds).toEqual(ids);
    });

    it.each([undefined, null, 'x', [], ['1', 7], ['1', '']])('leaves the list of articles out for %j', (ids) => {
      expect(parseLawText({ ...articlesBody(1), article_ids: ids })).not.toHaveProperty('articleIds');
    });

    it('accepts a law with no article', () => {
      expect(parseLawText({ total: 0, articles: [] })).toEqual({ articles: [], total: 0, complete: true });
    });

    it('stops at the limit of characters and says so', () => {
      const long = 'x'.repeat(250_000);
      const text = parseLawText(articlesBody(4, () => long))!;
      expect(text.articles).toHaveLength(2);
      expect(text.total).toBe(4);
      expect(text.complete).toBe(false);
    });

    it('serves a law that is one long article up to the limit, cut at a line', () => {
      const line = `${'y'.repeat(999)}\n`;
      const text = parseLawText({ articles: [{ article_id: 'texto_completo', text: line.repeat(700) }] })!;
      expect(text.articles).toHaveLength(1);
      expect(text.articles[0].text.length).toBeLessThanOrEqual(SERVED_CHARS_MAX);
      expect(text.articles[0].text.endsWith('y')).toBe(true);
      expect(text.complete).toBe(false);
    });

    it('does not believe a count smaller than what it holds', () => {
      expect(parseLawText({ total: 1, articles: articlesBody(3).articles })!.total).toBe(3);
    });
  });

  describe('readLawText', () => {
    it('asks for the law\'s articles and answers its text', async () => {
      const { fetchImpl, calls } = apiStub(() => Response.json(articlesBody(2)));
      const read = await readLawText(API, 'cpeum', null, { fetchImpl, now });

      expect(read).toEqual({
        kind: 'found',
        text: {
          articles: [
            { article_id: '1', text: 'Texto del artículo 1.' },
            { article_id: '2', text: 'Texto del artículo 2.' },
          ],
          total: 2,
          complete: true,
        },
      });
      expect(calls.map((c) => c.url)).toEqual([`${API}/laws/cpeum/articles/`]);
    });

    it('escapes the id in the address', async () => {
      const { fetchImpl, calls } = apiStub(() => Response.json(articlesBody(1)));
      await readLawText(API, 'ley federal/2', null, { fetchImpl, now });
      expect(calls[0].url).toBe(`${API}/laws/ley%20federal%2F2/articles/`);
    });

    // The API counts by address. The read must spend the visitor's allowance for
    // the site, not the web server's, which every visitor and crawler would share.
    it('asks on the visitor\'s behalf', async () => {
      const { fetchImpl, calls } = apiStub(() => Response.json(articlesBody(1)));
      await readLawText(API, 'cpeum', '203.0.113.9', { fetchImpl, now });
      expect(calls[0].headers['X-Forwarded-For']).toBe('203.0.113.9');
      expect(calls[0].headers.Origin).toBe('https://tezca.mx');
    });

    it('sends no visitor address when it has none', async () => {
      const { fetchImpl, calls } = apiStub(() => Response.json(articlesBody(1)));
      await readLawText(API, 'cpeum', null, { fetchImpl, now });
      expect(calls[0].headers).not.toHaveProperty('X-Forwarded-For');
      expect(calls[0].headers).not.toHaveProperty('Origin');
    });

    it('serves a law it holds without asking again, whoever asks', async () => {
      const { fetchImpl } = apiStub(() => Response.json(articlesBody(2)));
      await readLawText(API, 'cpeum', '203.0.113.9', { fetchImpl, now });
      clock += TEXT_TTL_MS - 1;
      const again = await readLawText(API, 'cpeum', '198.51.100.4', { fetchImpl, now });

      expect(again.kind).toBe('found');
      expect(fetchImpl).toHaveBeenCalledTimes(1);
    });

    it('asks again once the copy is old', async () => {
      const { fetchImpl } = apiStub(() => Response.json(articlesBody(2)));
      await readLawText(API, 'cpeum', null, { fetchImpl, now });
      clock += TEXT_TTL_MS;
      await readLawText(API, 'cpeum', null, { fetchImpl, now });
      expect(fetchImpl).toHaveBeenCalledTimes(2);
    });

    it.each([429, 500, 503])('keeps serving the copy it holds when a refresh answers %i', async (status) => {
      let ok = true;
      const { fetchImpl } = apiStub(() => (ok ? Response.json(articlesBody(2)) : new Response('', { status })));
      await readLawText(API, 'cpeum', null, { fetchImpl, now });
      ok = false;
      clock += TEXT_TTL_MS + 1;
      const read = await readLawText(API, 'cpeum', null, { fetchImpl, now });

      expect(read.kind).toBe('found');
    });

    it.each([404, 429, 500])('answers unavailable, with the status, when the API answers %i and nothing is held', async (status) => {
      const { fetchImpl } = apiStub(() => new Response('', { status }));
      expect(await readLawText(API, 'cpeum', null, { fetchImpl, now })).toEqual({ kind: 'unavailable', reason: `HTTP ${status}` });
    });

    it('does not remember a refusal: the next visitor is asked for', async () => {
      let ok = false;
      const { fetchImpl } = apiStub(() => (ok ? Response.json(articlesBody(1)) : new Response('', { status: 429 })));
      expect((await readLawText(API, 'cpeum', '203.0.113.9', { fetchImpl, now })).kind).toBe('unavailable');
      ok = true;
      expect((await readLawText(API, 'cpeum', '198.51.100.4', { fetchImpl, now })).kind).toBe('found');
    });

    it('never throws: a failed request or a body that is not JSON is unavailable', async () => {
      const failing = vi.fn(async () => {
        throw new Error('connect ECONNREFUSED');
      }) as unknown as typeof fetch;
      expect(await readLawText(API, 'a', null, { fetchImpl: failing, now })).toEqual({ kind: 'unavailable', reason: 'connect ECONNREFUSED' });

      const { fetchImpl } = apiStub(() => new Response('<html>', { status: 200 }));
      expect((await readLawText(API, 'b', null, { fetchImpl, now })).kind).toBe('unavailable');

      const malformed = apiStub(() => Response.json({ articles: 'no' }));
      expect(await readLawText(API, 'c', null, { fetchImpl: malformed.fetchImpl, now })).toEqual({ kind: 'unavailable', reason: 'malformed body' });
    });

    it('shares one request among readers of the same law at the same time', async () => {
      let release: (r: Response) => void = () => {};
      const pending = new Promise<Response>((resolve) => {
        release = resolve;
      });
      const { fetchImpl } = apiStub(() => pending);
      const first = readLawText(API, 'cpeum', '203.0.113.9', { fetchImpl, now });
      const second = readLawText(API, 'cpeum', '198.51.100.4', { fetchImpl, now });
      release(Response.json(articlesBody(1)));

      expect((await first).kind).toBe('found');
      expect((await second).kind).toBe('found');
      expect(fetchImpl).toHaveBeenCalledTimes(1);
    });

    it('holds no more than its limit and drops the law read longest ago', async () => {
      const big = 'z'.repeat(SERVED_CHARS_MAX - 10);
      const { fetchImpl } = apiStub(() => Response.json({ total: 1, articles: [{ article_id: '1', text: big }] }));
      const fits = Math.floor(CACHE_CHARS_MAX / (SERVED_CHARS_MAX - 9));
      for (let i = 0; i < fits + 2; i += 1) {
        await readLawText(API, `ley_${i}`, null, { fetchImpl, now });
      }

      const held = lawTextHeldForTests();
      expect(held.chars).toBeLessThanOrEqual(CACHE_CHARS_MAX);
      expect(held.laws).toBe(fits);

      // The first law was dropped and is asked for again; the last is still held.
      const before = (fetchImpl as unknown as { mock: { calls: unknown[] } }).mock.calls.length;
      await readLawText(API, `ley_${fits + 1}`, null, { fetchImpl, now });
      expect((fetchImpl as unknown as { mock: { calls: unknown[] } }).mock.calls.length).toBe(before);
      await readLawText(API, 'ley_0', null, { fetchImpl, now });
      expect((fetchImpl as unknown as { mock: { calls: unknown[] } }).mock.calls.length).toBe(before + 1);
    });

    it('keeps a law that was just read again', async () => {
      const big = 'z'.repeat(SERVED_CHARS_MAX - 10);
      const { fetchImpl } = apiStub(() => Response.json({ total: 1, articles: [{ article_id: '1', text: big }] }));
      const fits = Math.floor(CACHE_CHARS_MAX / (SERVED_CHARS_MAX - 9));
      for (let i = 0; i < fits; i += 1) await readLawText(API, `ley_${i}`, null, { fetchImpl, now });
      await readLawText(API, 'ley_0', null, { fetchImpl, now }); // read again: now the most recent
      await readLawText(API, 'otra', null, { fetchImpl, now }); // pushes the oldest out

      const calls = (fetchImpl as unknown as { mock: { calls: unknown[] } }).mock.calls.length;
      await readLawText(API, 'ley_0', null, { fetchImpl, now });
      expect((fetchImpl as unknown as { mock: { calls: unknown[] } }).mock.calls.length).toBe(calls);
    });
  });

  describe('clientAddress', () => {
    const from = (values: Record<string, string>) => (name: string) => values[name] ?? null;

    it('takes the address the edge names', () => {
      expect(clientAddress(from({ 'cf-connecting-ip': '203.0.113.9', 'x-forwarded-for': '198.51.100.4' }))).toBe('203.0.113.9');
    });

    it('takes an IPv6 address', () => {
      expect(clientAddress(from({ 'cf-connecting-ip': '2001:db8::1' }))).toBe('2001:db8::1');
    });

    it('without the edge\'s header, takes the rightmost public address of X-Forwarded-For', () => {
      expect(clientAddress(from({ 'x-forwarded-for': '198.51.100.4, 203.0.113.9, 10.42.0.7' }))).toBe('203.0.113.9');
    });

    // The left of X-Forwarded-For is whatever the visitor sent.
    it('does not believe the left of X-Forwarded-For', () => {
      expect(clientAddress(from({ 'x-forwarded-for': '1.1.1.1, 203.0.113.9' }))).toBe('203.0.113.9');
    });

    it.each([
      ['nothing', {}],
      ['only private hops', { 'x-forwarded-for': '10.42.0.7, 192.168.1.2, 172.20.0.1, 127.0.0.1, 100.64.0.9' }],
      ['a private edge value', { 'cf-connecting-ip': '10.0.0.1' }],
      ['words', { 'cf-connecting-ip': 'unknown', 'x-forwarded-for': 'not an address' }],
      ['an address with a port', { 'x-forwarded-for': '203.0.113.9:443' }],
      ['a value that tries to add a header', { 'cf-connecting-ip': '203.0.113.9\r\nX-Evil: 1' }],
      ['local IPv6', { 'x-forwarded-for': '::1, fd00::1, fe80::1' }],
    ])('answers null for %s', (_name, values) => {
      expect(clientAddress(from(values))).toBeNull();
    });
  });
});
