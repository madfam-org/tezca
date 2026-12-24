import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest';
import {
  COLD_BUDGET_MS,
  HEADS_TTL_MS,
  REFRESH_RETRY_MS,
  SINGLE_TTL_MS,
  UNKNOWN_TTL_MS,
  lookupLawHead,
  parseLawHeads,
  resetLawHeads,
} from '@/lib/law-heads';

const API = 'http://api.test/api/v1';
const FIELDS = ['id', 'updated_at', 'name', 'short_name', 'tier', 'category', 'state', 'status', 'source_url'];

function headsBody(rows: unknown[][], fields: string[] = FIELDS) {
  return { count: rows.length, generated_at: '2026-12-24T10:00:00Z', fields, laws: rows };
}

const CPEUM = ['cpeum', '2026-11-20T08:15:00Z', 'Constitución Política de los Estados Unidos Mexicanos', 'CPEUM', 'federal', 'constitucion', null, 'vigente', 'https://www.diputados.gob.mx/LeyesBiblio/pdf/CPEUM.pdf'];
const VER = ['30_75167', null, 'Ley Número 573 de los Derechos de Niñas, Niños y Adolescentes', null, 'state', 'ley', 'Veracruz', null, null];

/** A fetch stub that answers by path and records what was asked. */
function apiStub(routes: Record<string, () => Response | Promise<Response>>) {
  const calls: string[] = [];
  const fetchImpl = vi.fn(async (input: RequestInfo | URL) => {
    const url = String(input);
    calls.push(url);
    const path = url.replace(API, '');
    const route = routes[path];
    if (!route) return new Response('no route', { status: 500 });
    return route();
  }) as unknown as typeof fetch;
  return { fetchImpl, calls };
}

describe('lib/law-heads', () => {
  beforeEach(() => {
    resetLawHeads();
    vi.spyOn(console, 'error').mockImplementation(() => {});
    vi.spyOn(console, 'info').mockImplementation(() => {});
    vi.spyOn(console, 'warn').mockImplementation(() => {});
  });
  afterEach(() => {
    resetLawHeads();
    vi.useRealTimers();
    vi.restoreAllMocks();
  });

  describe('parseLawHeads', () => {
    it('maps each row by the names in `fields`, whatever their order', () => {
      const byId = parseLawHeads(headsBody([['Ley Federal del Trabajo', 'lft', 'federal']], ['name', 'id', 'tier']));
      expect(byId?.get('lft')).toEqual({
        id: 'lft',
        name: 'Ley Federal del Trabajo',
        shortName: null,
        tier: 'federal',
        category: null,
        state: null,
        status: null,
        sourceUrl: null,
        updatedAt: null,
      });
    });

    it('ignores a field it does not know, so the API may add one', () => {
      const byId = parseLawHeads(headsBody([['lft', 'Ley Federal del Trabajo', 42]], ['id', 'name', 'article_count']));
      expect(byId?.get('lft')?.name).toBe('Ley Federal del Trabajo');
    });

    it('turns empty values into null and keeps a real date', () => {
      const byId = parseLawHeads(headsBody([CPEUM, ['x', 'not a date', 'Ley X', '', '', '   ', null, null, null]]));
      expect(byId?.get('cpeum')?.updatedAt).toBe('2026-11-20T08:15:00Z');
      expect(byId?.get('x')).toMatchObject({ shortName: null, tier: null, category: null, updatedAt: null });
    });

    it('uses the id as the name of a law that has none', () => {
      expect(parseLawHeads(headsBody([['lft', null, null]], ['id', 'updated_at', 'name']))?.get('lft')?.name).toBe('lft');
    });

    it.each([
      ['not an object', 'nope'],
      ['no fields', { laws: [['cpeum']] }],
      ['fields without id', { fields: ['name'], laws: [['x']] }],
      ['fields without name', { fields: ['id'], laws: [['x']] }],
      ['no laws', { fields: FIELDS, laws: [] }],
      ['a row that is not a list', { fields: FIELDS, laws: [{ id: 'cpeum' }] }],
      ['rows with no id at all', { fields: FIELDS, laws: [[null, null, 'Sin id']] }],
    ])('answers null for %s', (_, body) => {
      expect(parseLawHeads(body)).toBeNull();
    });
  });

  describe('lookupLawHead', () => {
    it('finds a law in the inventory with one request for every law', async () => {
      const { fetchImpl, calls } = apiStub({ '/law-heads/': () => Response.json(headsBody([CPEUM, VER])) });

      const first = await lookupLawHead(API, 'cpeum', { fetchImpl });
      const second = await lookupLawHead(API, '30_75167', { fetchImpl });

      expect(first).toMatchObject({ kind: 'found', law: { id: 'cpeum', shortName: 'CPEUM', tier: 'federal' } });
      expect(second).toMatchObject({ kind: 'found', law: { state: 'Veracruz', tier: 'state' } });
      expect(calls).toEqual([`${API}/law-heads/`]);
    });

    it('asks for one law the inventory does not hold, and remembers the answer', async () => {
      const { fetchImpl, calls } = apiStub({
        '/law-heads/': () => Response.json(headsBody([CPEUM])),
        '/laws/nueva_ley/': () => Response.json({ id: 'nueva_ley', name: 'Ley Nueva', tier: 'federal', state: 'Nueva' }),
      });

      const found = await lookupLawHead(API, 'nueva_ley', { fetchImpl });
      await lookupLawHead(API, 'nueva_ley', { fetchImpl });

      // `state` from the detail endpoint is a guess from the id: not taken.
      expect(found).toMatchObject({ kind: 'found', law: { id: 'nueva_ley', name: 'Ley Nueva', state: null } });
      expect(calls.filter((u) => u.endsWith('/laws/nueva_ley/'))).toHaveLength(1);
    });

    it('says missing only when the API answers 404', async () => {
      const { fetchImpl } = apiStub({
        '/law-heads/': () => Response.json(headsBody([CPEUM])),
        '/laws/no_existe/': () => Response.json({ detail: 'Not found.' }, { status: 404 }),
      });
      expect(await lookupLawHead(API, 'no_existe', { fetchImpl })).toEqual({ kind: 'missing' });
    });

    it.each([429, 500, 503])('says unknown, never missing, when the API answers %i', async (status) => {
      const { fetchImpl } = apiStub({
        '/law-heads/': () => new Response('', { status }),
        '/laws/cpeum/': () => new Response('', { status }),
      });
      expect(await lookupLawHead(API, 'cpeum', { fetchImpl })).toEqual({ kind: 'unknown' });
    });

    it('says unknown when the API cannot be reached', async () => {
      const fetchImpl = vi.fn(async () => {
        throw new TypeError('fetch failed');
      }) as unknown as typeof fetch;
      expect(await lookupLawHead(API, 'cpeum', { fetchImpl })).toEqual({ kind: 'unknown' });
    });

    it('escapes the id in the address of the single read', async () => {
      const { fetchImpl, calls } = apiStub({ '/law-heads/': () => Response.json(headsBody([CPEUM])) });
      await lookupLawHead(API, 'ley federal/del trabajo', { fetchImpl });
      expect(calls).toContain(`${API}/laws/${encodeURIComponent('ley federal/del trabajo')}/`);
    });

    it('does not ask a throttled API again for the same law until the short wait has passed', async () => {
      let now = 1_000_000;
      const { fetchImpl, calls } = apiStub({
        '/law-heads/': () => Response.json(headsBody([CPEUM])),
        '/laws/otra/': () => new Response('', { status: 429 }),
      });
      const options = { fetchImpl, now: () => now };

      await lookupLawHead(API, 'otra', options);
      await lookupLawHead(API, 'otra', options);
      expect(calls.filter((u) => u.endsWith('/laws/otra/'))).toHaveLength(1);

      now += UNKNOWN_TTL_MS + 1;
      await lookupLawHead(API, 'otra', options);
      expect(calls.filter((u) => u.endsWith('/laws/otra/'))).toHaveLength(2);
    });

    it('forgets a missing law after its time, so a law ingested later is found', async () => {
      let now = 1_000_000;
      let exists = false;
      const { fetchImpl } = apiStub({
        '/law-heads/': () => Response.json(headsBody([CPEUM])),
        '/laws/tardia/': () =>
          exists ? Response.json({ id: 'tardia', name: 'Ley Tardía' }) : new Response('', { status: 404 }),
      });
      const options = { fetchImpl, now: () => now };

      expect((await lookupLawHead(API, 'tardia', options)).kind).toBe('missing');
      exists = true;
      expect((await lookupLawHead(API, 'tardia', options)).kind).toBe('missing');
      now += SINGLE_TTL_MS + 1;
      expect((await lookupLawHead(API, 'tardia', options)).kind).toBe('found');
    });

    it('serves the copy it holds while a refresh runs, and takes the new one after', async () => {
      let now = 1_000_000;
      let body = headsBody([CPEUM]);
      const { fetchImpl, calls } = apiStub({ '/law-heads/': () => Response.json(body) });
      const options = { fetchImpl, now: () => now };

      await lookupLawHead(API, 'cpeum', options);
      body = headsBody([CPEUM, VER]);
      now += HEADS_TTL_MS + 1;

      // Stale: answered at once from the old copy, refresh started behind it.
      expect((await lookupLawHead(API, 'cpeum', options)).kind).toBe('found');
      await vi.waitFor(() => expect(calls.filter((u) => u.endsWith('/law-heads/'))).toHaveLength(2));
      // The refresh logs once it has landed; only then is the new law asked for.
      await vi.waitFor(() => expect(console.info).toHaveBeenCalledTimes(2));
      expect((await lookupLawHead(API, '30_75167', options)).kind).toBe('found');
      expect(calls.some((u) => u.includes('/laws/'))).toBe(false);
    });

    it('keeps the last copy when a refresh fails, and waits before trying again', async () => {
      let now = 1_000_000;
      let fail = false;
      const { fetchImpl, calls } = apiStub({
        '/law-heads/': () => (fail ? new Response('', { status: 503 }) : Response.json(headsBody([CPEUM]))),
      });
      const options = { fetchImpl, now: () => now };
      const refreshes = () => calls.filter((u) => u.endsWith('/law-heads/')).length;

      await lookupLawHead(API, 'cpeum', options);
      fail = true;
      now += HEADS_TTL_MS + 1;

      expect((await lookupLawHead(API, 'cpeum', options)).kind).toBe('found');
      await vi.waitFor(() => expect(refreshes()).toBe(2));
      await vi.waitFor(() => expect(console.error).toHaveBeenCalled());

      // Inside the wait: no third request, the old copy still answers.
      expect((await lookupLawHead(API, 'cpeum', options)).kind).toBe('found');
      expect(refreshes()).toBe(2);

      now += REFRESH_RETRY_MS + 1;
      await lookupLawHead(API, 'cpeum', options);
      await vi.waitFor(() => expect(refreshes()).toBe(3));
    });

    it('on a new process waits for the inventory only up to the cold budget, then asks for the one law', async () => {
      vi.useFakeTimers({ toFake: ['setTimeout', 'clearTimeout'] });
      let release: (r: Response) => void = () => {};
      const { fetchImpl, calls } = apiStub({
        '/law-heads/': () => new Promise<Response>((resolve) => { release = resolve; }),
        '/laws/cpeum/': () => Response.json({ id: 'cpeum', name: 'Constitución Política' }),
      });

      const pending = lookupLawHead(API, 'cpeum', { fetchImpl });
      await vi.advanceTimersByTimeAsync(COLD_BUDGET_MS + 1);
      expect(await pending).toMatchObject({ kind: 'found', law: { name: 'Constitución Política' } });
      expect(calls).toEqual([`${API}/law-heads/`, `${API}/laws/cpeum/`]);

      // The slow inventory still lands, and answers the next request itself.
      release(Response.json(headsBody([CPEUM, VER])));
      await vi.advanceTimersByTimeAsync(0);
      expect(await lookupLawHead(API, '30_75167', { fetchImpl })).toMatchObject({ kind: 'found' });
      expect(calls).toHaveLength(2);
    });

    it('an empty id is missing without asking anything', async () => {
      const { fetchImpl, calls } = apiStub({});
      expect(await lookupLawHead(API, '', { fetchImpl })).toEqual({ kind: 'missing' });
      expect(calls).toEqual([]);
    });
  });
});
