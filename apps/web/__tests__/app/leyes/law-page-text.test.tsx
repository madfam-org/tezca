import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest';
import { renderToStaticMarkup } from 'react-dom/server';

// The reader's tools are not under test here: what the page hands them is.
vi.mock('@/components/laws/LawDetail', () => ({
  LawDetail: ({ lawId, served }: { lawId: string; served?: { articles: { article_id: string; text: string }[]; complete: boolean } }) => (
    <div data-testid="law-detail" data-law-id={lawId} data-served={served ? String(served.articles.length) : 'none'} data-complete={String(served?.complete)}>
      {served?.articles.map((article) => (
        <p key={article.article_id}>{article.text}</p>
      ))}
    </div>
  ),
}));

vi.mock('next/navigation', () => ({
  notFound: () => {
    throw new Error('NEXT_NOT_FOUND');
  },
}));

let requestHeaders = new Headers();
vi.mock('next/headers', () => ({
  headers: async () => requestHeaders,
}));

import LawDetailPage from '@/app/leyes/[id]/page';
import { resetLawHeads } from '@/lib/law-heads';
import { resetLawTextForTests } from '@/lib/law-text';

const HEADS = {
  count: 1,
  fields: ['id', 'updated_at', 'name', 'short_name', 'tier', 'category', 'state', 'status', 'source_url'],
  laws: [['cpeum', '2026-11-20T08:15:00Z', 'Constitución Política de los Estados Unidos Mexicanos', 'CPEUM', 'federal', 'constitucion', null, 'vigente', null]],
};

const ARTICLES = {
  law_id: 'cpeum',
  total: 2,
  articles: [
    { article_id: '1', kind: 'articulo', text: 'En los Estados Unidos Mexicanos todas las personas gozarán de los derechos humanos.' },
    { article_id: '2', kind: 'articulo', text: 'La Nación Mexicana es única e indivisible.' },
  ],
};

function stubApi({ articlesStatus = 200 } = {}) {
  const fetchMock = vi.fn(async (input: RequestInfo | URL, _init?: RequestInit) => {
    const url = String(input);
    if (url.endsWith('/law-heads/')) return Response.json(HEADS);
    if (url.endsWith('/articles/')) {
      return articlesStatus === 200 ? Response.json(ARTICLES) : new Response('', { status: articlesStatus });
    }
    return new Response('', { status: 404 });
  });
  vi.stubGlobal('fetch', fetchMock);
  return fetchMock;
}

const params = (id: string) => ({ params: Promise.resolve({ id }) });
const articleCalls = (fetchMock: ReturnType<typeof stubApi>) =>
  fetchMock.mock.calls.filter(([input]) => String(input).endsWith('/articles/'));

describe('app/leyes/[id] text', () => {
  beforeEach(() => {
    resetLawHeads();
    resetLawTextForTests();
    requestHeaders = new Headers({ 'cf-connecting-ip': '203.0.113.9' });
    vi.spyOn(console, 'error').mockImplementation(() => {});
    vi.spyOn(console, 'info').mockImplementation(() => {});
  });
  afterEach(() => {
    resetLawHeads();
    resetLawTextForTests();
    vi.unstubAllGlobals();
    vi.restoreAllMocks();
  });

  // The fault of 2026-12-25: 0 of 45 law pages carried one article as served.
  it('serves the law\'s text in the page', async () => {
    stubApi();
    const html = renderToStaticMarkup(await LawDetailPage(params('cpeum')));

    expect(html).toContain('todas las personas gozarán de los derechos humanos');
    expect(html).toContain('La Nación Mexicana es única e indivisible.');
    expect(html).toContain('data-served="2"');
    expect(html).toContain('data-complete="true"');
  });

  it('reads the text on the visitor\'s behalf, with one request', async () => {
    const fetchMock = stubApi();
    await LawDetailPage(params('cpeum'));

    const calls = articleCalls(fetchMock);
    expect(calls).toHaveLength(1);
    expect(String(calls[0][0])).toMatch(/\/laws\/cpeum\/articles\/$/);
    expect((calls[0][1]?.headers as Record<string, string>)['X-Forwarded-For']).toBe('203.0.113.9');
  });

  it('does not pass on an address the visitor wrote', async () => {
    requestHeaders = new Headers({ 'x-forwarded-for': '1.1.1.1, 198.51.100.4, 10.42.0.7' });
    const fetchMock = stubApi();
    await LawDetailPage(params('cpeum'));

    expect((articleCalls(fetchMock)[0][1]?.headers as Record<string, string>)['X-Forwarded-For']).toBe('198.51.100.4');
  });

  it('serves a second visitor from memory, with no request', async () => {
    const fetchMock = stubApi();
    await LawDetailPage(params('cpeum'));
    requestHeaders = new Headers({ 'cf-connecting-ip': '198.51.100.4' });
    const html = renderToStaticMarkup(await LawDetailPage(params('cpeum')));

    expect(articleCalls(fetchMock)).toHaveLength(1);
    expect(html).toContain('La Nación Mexicana es única e indivisible.');
  });

  it.each([429, 500])('still serves the page, without the text, when the API answers %i', async (status) => {
    stubApi({ articlesStatus: status });
    const html = renderToStaticMarkup(await LawDetailPage(params('cpeum')));

    expect(html).toContain('data-testid="law-detail"');
    expect(html).toContain('data-served="none"');
    expect(html).toContain('application/ld+json'); // the head is from the inventory, untouched
  });
});
