import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest';
import { renderToStaticMarkup } from 'react-dom/server';

vi.mock('@/components/laws/LawDetail', () => ({
  LawDetail: ({ lawId }: { lawId: string }) => <div data-testid="law-detail">{lawId}</div>,
}));

class NotFoundSignal extends Error {}
vi.mock('next/navigation', () => ({
  notFound: () => {
    throw new NotFoundSignal('NEXT_NOT_FOUND');
  },
}));

// The page reads the visitor's address to ask for the law's text on their behalf.
vi.mock('next/headers', () => ({
  headers: async () => new Headers({ 'cf-connecting-ip': '203.0.113.9' }),
}));

import LawDetailPage, { generateMetadata } from '@/app/leyes/[id]/page';
import { resetLawHeads } from '@/lib/law-heads';
import { resetLawTextForTests } from '@/lib/law-text';

const FIELDS = ['id', 'updated_at', 'name', 'short_name', 'tier', 'category', 'state', 'status', 'source_url'];
const HEADS = {
  count: 2,
  fields: FIELDS,
  laws: [
    ['cpeum', '2026-11-20T08:15:00Z', 'Constitución Política de los Estados Unidos Mexicanos', 'CPEUM', 'federal', 'constitucion', null, 'vigente', 'https://www.diputados.gob.mx/LeyesBiblio/pdf/CPEUM.pdf'],
    ['30_75167', null, 'Ley Número 573 de los Derechos de Niñas, Niños y Adolescentes', null, 'state', 'ley', 'Veracruz', null, null],
  ],
};

/** Stub the API: the inventory, and a status for any single-law read. */
function stubApi({ heads = HEADS as unknown, headsStatus = 200, singleStatus = 404, single = {} as unknown } = {}) {
  const fetchMock = vi.fn(async (input: RequestInfo | URL) => {
    const url = String(input);
    if (url.endsWith('/law-heads/')) {
      return headsStatus === 200 ? Response.json(heads) : new Response('', { status: headsStatus });
    }
    return singleStatus === 200 ? Response.json(single) : new Response('', { status: singleStatus });
  });
  vi.stubGlobal('fetch', fetchMock);
  return fetchMock;
}

const params = (id: string) => ({ params: Promise.resolve({ id }) });

describe('app/leyes/[id] head', () => {
  beforeEach(() => {
    resetLawHeads();
    resetLawTextForTests();
    vi.spyOn(console, 'error').mockImplementation(() => {});
    vi.spyOn(console, 'info').mockImplementation(() => {});
    vi.spyOn(console, 'warn').mockImplementation(() => {});
  });
  afterEach(() => {
    resetLawHeads();
    resetLawTextForTests();
    vi.unstubAllGlobals();
    vi.restoreAllMocks();
  });

  it('gives a law its own title, description, canonical address and Open Graph tags', async () => {
    stubApi();
    const meta = await generateMetadata(params('cpeum'));

    expect(meta.title).toBe('Constitución Política de los Estados Unidos Mexicanos — Tezca');
    expect(meta.description).toBe(
      'Constitución Política de los Estados Unidos Mexicanos — Federal · Constitución. Texto completo en formato digital.',
    );
    expect(meta.alternates?.canonical).toBe('https://tezca.mx/leyes/cpeum');
    expect(meta.openGraph).toMatchObject({
      title: 'Constitución Política de los Estados Unidos Mexicanos',
      url: 'https://tezca.mx/leyes/cpeum',
      type: 'article',
    });
    expect(meta.twitter).toMatchObject({ card: 'summary_large_image' });
  });

  it('labels a state law as Estatal', async () => {
    stubApi();
    const meta = await generateMetadata(params('30_75167'));
    expect(meta.description).toContain('— Estatal · Ley.');
  });

  it('renders the head of every law in the inventory with one request to the API, not one per page', async () => {
    const fetchMock = stubApi();
    await generateMetadata(params('cpeum'));
    await generateMetadata(params('30_75167'));
    await LawDetailPage(params('cpeum'));

    // The law's text is its own read, on the visitor's behalf (law-page-text.test.tsx).
    const forTheHead = fetchMock.mock.calls.map(([input]) => String(input)).filter((url) => !url.endsWith('/articles/'));
    expect(forTheHead).toHaveLength(1);
    expect(forTheHead[0]).toMatch(/\/law-heads\/$/);
  });

  // The fault of 2026-12-24: a throttled API made every law «Ley no encontrada»
  // with the home page as its canonical address.
  it.each([429, 500])('never says «not found» when the API answers %i', async (status) => {
    stubApi({ headsStatus: status, singleStatus: status });
    const meta = await generateMetadata(params('cpeum'));

    expect(JSON.stringify(meta)).not.toMatch(/no encontrada/i);
    // The site's own title. Undeclared, it would be the catalogue's, «Leyes — Tezca».
    expect(meta.title).toBe('Tezca — El Espejo de la Ley');
    expect(meta.alternates?.canonical).toBe('https://tezca.mx/leyes/cpeum');
    expect(meta.openGraph).toMatchObject({ url: 'https://tezca.mx/leyes/cpeum' });
  });

  it('still renders the reader when the law could not be read', async () => {
    stubApi({ headsStatus: 429, singleStatus: 429 });
    const html = renderToStaticMarkup(await LawDetailPage(params('cpeum')));
    expect(html).toContain('data-testid="law-detail"');
    expect(html).not.toContain('application/ld+json');
  });

  it('answers not found for a law the API says does not exist', async () => {
    stubApi({ singleStatus: 404 });
    await expect(generateMetadata(params('no_existe'))).rejects.toBeInstanceOf(NotFoundSignal);
    await expect(LawDetailPage(params('no_existe'))).rejects.toBeInstanceOf(NotFoundSignal);
  });

  it('finds a law ingested after the inventory was read', async () => {
    stubApi({ singleStatus: 200, single: { id: 'nueva', name: 'Ley Nueva', tier: 'federal' } });
    const meta = await generateMetadata(params('nueva'));
    expect(meta.title).toBe('Ley Nueva — Tezca');
  });

  it('writes the canonical address as the sitemap writes it', async () => {
    stubApi({ singleStatus: 200, single: { id: 'ley federal/del trabajo', name: 'Ley Federal del Trabajo' } });
    const meta = await generateMetadata(params(encodeURIComponent('ley federal/del trabajo')));
    expect(meta.alternates?.canonical).toBe(`https://tezca.mx/leyes/${encodeURIComponent('ley federal/del trabajo')}`);
  });

  it('does not fail on a malformed escape in the address', async () => {
    stubApi({ singleStatus: 404 });
    await expect(generateMetadata(params('%E0%A4%A'))).rejects.toBeInstanceOf(NotFoundSignal);
  });

  it('renders the structured data from the same inventory', async () => {
    stubApi();
    const html = renderToStaticMarkup(await LawDetailPage(params('30_75167')));
    const json = html.match(/<script type="application\/ld\+json">(.*?)<\/script>/)?.[1];
    expect(json).toBeTruthy();
    const data = JSON.parse(json as string);
    expect(data).toMatchObject({
      '@type': 'Legislation',
      name: 'Ley Número 573 de los Derechos de Niñas, Niños y Adolescentes',
      url: 'https://tezca.mx/leyes/30_75167',
      jurisdiction: { name: 'Veracruz, México' },
    });
  });

  // The column `category` holds the API's keys, some in English (`lib/law-labels.ts`).
  it.each([
    ['constitutional', '— Federal · Constitucional.', 'Constitucional'],
    ['intellectual_property', '— Federal · Propiedad intelectual.', 'Propiedad intelectual'],
    ['uncategorized', '— Federal. Texto completo', 'Federal'],
    [null, '— Federal. Texto completo', 'Federal'],
  ])('says the category «%s» in words, in the description and in the structured data', async (category, inDescription, legislationType) => {
    stubApi({ heads: { fields: FIELDS, laws: [['una', null, 'Ley de prueba', null, 'federal', category, null, null, null]] } });
    const meta = await generateMetadata(params('una'));
    expect(meta.description).toContain(inDescription);
    if (category) expect(meta.description).not.toContain(category);

    const html = renderToStaticMarkup(await LawDetailPage(params('una')));
    const json = html.match(/<script type="application\/ld\+json">(.*?)<\/script>/)?.[1];
    expect(JSON.parse(json as string).legislationType).toBe(legislationType);
  });

  it('escapes `<` in the structured data', async () => {
    stubApi({
      heads: { fields: FIELDS, laws: [['x', null, 'Ley </script><script>alert(1)</script>', null, null, null, null, null, null]] },
    });
    const html = renderToStaticMarkup(await LawDetailPage(params('x')));
    expect(html).not.toContain('</script><script>alert(1)');
    expect(html).toContain('\\u003c/script>');
  });
});
