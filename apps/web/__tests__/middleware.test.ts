// @vitest-environment node
import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest';
import { NextRequest } from 'next/server';

/**
 * A law that does not exist answers HTTP 404, decided before the page renders.
 *
 * Measured on 2026-12-24 in an app with this route's structure (a `loading.tsx`
 * at the root and on the route): `notFound()` called from the page, or from
 * `generateMetadata`, answered 200 with a `noindex` tag, for a browser and for
 * a crawler alike, because the stream had already sent its status. A rewrite
 * from the middleware to a path nothing matches answered 404 with the
 * not-found page. That is what these tests hold.
 */

const janua = vi.hoisted(() => ({ handler: vi.fn() }));
vi.mock('@janua/nextjs/middleware', () => ({
  createJanuaMiddleware: () => janua.handler,
}));

import middleware, { config } from '@/middleware';
import { resetCategoryList } from '@/lib/categories';
import { resetLawHeads } from '@/lib/law-heads';
import { LAW_NOT_FOUND_PATH } from '@/lib/law-route';

const FIELDS = ['id', 'updated_at', 'name', 'short_name', 'tier', 'category', 'state', 'status', 'source_url'];
const HEADS = { count: 1, fields: FIELDS, laws: [['cpeum', null, 'Constitución Política', null, 'federal', null, null, null, null]] };

/** Stub the API: the inventory, and a status for any single-law read. */
function stubApi({ headsStatus = 200, singleStatus = 404 } = {}) {
  const fetchMock = vi.fn(async (input: RequestInfo | URL) => {
    const url = String(input);
    if (url.endsWith('/law-heads/')) {
      return headsStatus === 200 ? Response.json(HEADS) : new Response('', { status: headsStatus });
    }
    return singleStatus === 200
      ? Response.json({ id: 'nueva', name: 'Ley Nueva' })
      : new Response('', { status: singleStatus });
  });
  vi.stubGlobal('fetch', fetchMock);
  return fetchMock;
}

const request = (path: string, method = 'GET') => new NextRequest(`https://tezca.mx${path}`, { method });

describe('middleware: a law that does not exist', () => {
  beforeEach(() => {
    resetLawHeads();
    janua.handler.mockReset();
    janua.handler.mockResolvedValue('went-on');
    vi.spyOn(console, 'error').mockImplementation(() => {});
    vi.spyOn(console, 'info').mockImplementation(() => {});
    vi.spyOn(console, 'warn').mockImplementation(() => {});
  });
  afterEach(() => {
    resetLawHeads();
    vi.unstubAllGlobals();
    vi.restoreAllMocks();
  });

  it('answers 404 with the not-found page when the API says the law does not exist', async () => {
    stubApi({ singleStatus: 404 });
    const response = (await middleware(request('/leyes/no_existe'))) as Response;
    expect(response.status).toBe(404);
    expect(response.headers.get('x-middleware-rewrite')).toBe(`https://tezca.mx${LAW_NOT_FOUND_PATH}`);
    expect(janua.handler).not.toHaveBeenCalled();
  });

  it('lets a law of the inventory through, without asking the API for it', async () => {
    const fetchMock = stubApi();
    expect(await middleware(request('/leyes/cpeum'))).toBe('went-on');
    expect(fetchMock).toHaveBeenCalledTimes(1); // the inventory, once
    expect(await middleware(request('/leyes/cpeum/'))).toBe('went-on');
    expect(fetchMock).toHaveBeenCalledTimes(1);
  });

  it('lets through a law ingested after the inventory was read', async () => {
    stubApi({ singleStatus: 200 });
    expect(await middleware(request('/leyes/nueva'))).toBe('went-on');
  });

  // An API that cannot be reached must not unpublish every law.
  it.each([429, 500, 503])('never answers 404 when the API answers %i', async (status) => {
    stubApi({ headsStatus: status, singleStatus: status });
    expect(await middleware(request('/leyes/cpeum'))).toBe('went-on');
    expect(await middleware(request('/leyes/no_existe'))).toBe('went-on');
  });

  it('never answers 404 when the API cannot be reached at all', async () => {
    vi.stubGlobal('fetch', vi.fn(async () => { throw new TypeError('fetch failed'); }));
    expect(await middleware(request('/leyes/cpeum'))).toBe('went-on');
  });

  it('asks nothing for a path that is not a law\'s own page', async () => {
    const fetchMock = stubApi();
    for (const path of ['/', '/leyes', '/leyes/', '/leyes/cpeum/opengraph-image', '/busqueda', '/estados/jalisco']) {
      expect(await middleware(request(path))).toBe('went-on');
    }
    expect(fetchMock).not.toHaveBeenCalled();
  });

  it('decides only for GET and HEAD', async () => {
    const fetchMock = stubApi({ singleStatus: 404 });
    expect(await middleware(request('/leyes/no_existe', 'POST'))).toBe('went-on');
    expect(fetchMock).not.toHaveBeenCalled();
    expect(((await middleware(request('/leyes/no_existe', 'HEAD'))) as Response).status).toBe(404);
  });

  it('keeps the matcher it had: every page, no static file', () => {
    expect(config.matcher).toHaveLength(1);
    const pattern = new RegExp(`^${config.matcher[0]}$`);
    expect(pattern.test('/leyes/cpeum')).toBe(true);
    expect(pattern.test('/_next/static/chunk.js')).toBe(false);
    expect(pattern.test('/favicon.ico')).toBe(false);
  });
});

describe('middleware: a state or category that does not exist', () => {
  const stubCategories = (answer: () => Response) => {
    const fetchMock = vi.fn(async () => answer());
    vi.stubGlobal('fetch', fetchMock);
    return fetchMock;
  };
  const statusOf = async (path: string) => {
    const response = await middleware(request(path));
    return (response as unknown) === 'went-on' ? 'went-on' : (response as Response).status;
  };

  beforeEach(() => {
    resetCategoryList();
    janua.handler.mockReset();
    janua.handler.mockResolvedValue('went-on');
  });
  afterEach(() => {
    vi.unstubAllGlobals();
  });

  it('knows a state by its slug and by its name, and asks nobody', async () => {
    const fetchMock = stubCategories(() => Response.json([]));
    expect(await statusOf('/estados')).toBe('went-on');
    expect(await statusOf('/estados/nuevo_leon')).toBe('went-on');
    expect(await statusOf(`/estados/${encodeURIComponent('Nuevo León')}`)).toBe('went-on');
    expect(await statusOf('/estados/atlantida')).toBe(404);
    expect(fetchMock).not.toHaveBeenCalled();
  });

  it('lets through the seven areas and the categories of the API, and no other', async () => {
    const fetchMock = stubCategories(() => Response.json([{ category: 'reglamento' }]));
    expect(await statusOf('/categorias')).toBe('went-on');
    expect(await statusOf('/categorias/laboral')).toBe('went-on');
    expect(fetchMock).not.toHaveBeenCalled();
    expect(await statusOf('/categorias/reglamento')).toBe('went-on');
    expect(await statusOf(`/categorias/${encodeURIComponent('Leyes Generales')}`)).toBe(404);
    expect(await statusOf('/categorias/constructor')).toBe(404);
    expect(fetchMock).toHaveBeenCalledTimes(1);
  });

  it('never answers 404 for a category when the list cannot be read', async () => {
    const fetchMock = stubCategories(() => new Response('', { status: 429 }));
    expect(await statusOf('/categorias/reglamento')).toBe('went-on');
    expect(await statusOf('/categorias/otra')).toBe('went-on');
    expect(fetchMock).toHaveBeenCalledTimes(1);
  });
});
