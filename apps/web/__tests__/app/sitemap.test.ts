import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest';
import sitemap, { dynamic } from '@/app/sitemap';
import { REQUEST_BUDGET_MS, resetLawInventory } from '@/lib/sitemap-laws';

describe('app/sitemap', () => {
  beforeEach(() => {
    resetLawInventory();
    vi.spyOn(console, 'error').mockImplementation(() => {});
    vi.spyOn(console, 'info').mockImplementation(() => {});
    vi.spyOn(console, 'warn').mockImplementation(() => {});
  });
  afterEach(() => {
    resetLawInventory();
    vi.useRealTimers();
    vi.unstubAllGlobals();
    vi.restoreAllMocks();
  });

  it('is rendered per request, never baked into the image at build', () => {
    expect(dynamic).toBe('force-dynamic');
  });

  it('lists every law page next to the static routes', async () => {
    vi.stubGlobal(
      'fetch',
      vi.fn(async () =>
        Response.json({ count: 2, results: [{ id: 'cpeum' }, { id: 'ley federal/del trabajo' }] }),
      ),
    );
    const urls = (await sitemap()).map((entry) => entry.url);
    expect(urls).toContain('https://tezca.mx/leyes');
    expect(urls).toContain('https://tezca.mx/leyes/cpeum');
    expect(urls).toContain(`https://tezca.mx/leyes/${encodeURIComponent('ley federal/del trabajo')}`);
  });

  it('lists the seven categories that have a page', async () => {
    vi.stubGlobal('fetch', vi.fn(async () => Response.json({ count: 1, results: [{ id: 'cpeum' }] })));
    const categories = (await sitemap()).map((entry) => entry.url).filter((url) => url.includes('/categorias/'));
    expect(categories).toEqual(
      ['civil', 'penal', 'mercantil', 'fiscal', 'laboral', 'administrativo', 'constitucional'].map(
        (slug) => `https://tezca.mx/categorias/${slug}`,
      ),
    );
  });

  it('takes each law page\'s lastModified from /law-index/', async () => {
    const fetchMock = vi.fn(async () =>
      Response.json({
        count: 2,
        generated_at: '2026-11-27T10:00:00Z',
        laws: [
          ['cpeum', '2026-11-20T08:15:00Z'],
          ['lft', null],
        ],
      }),
    );
    vi.stubGlobal('fetch', fetchMock);
    const entries = await sitemap();
    const byUrl = new Map(entries.map((entry) => [entry.url, entry]));
    expect(byUrl.get('https://tezca.mx/leyes/cpeum')?.lastModified).toEqual(
      new Date('2026-11-20T08:15:00Z'),
    );
    expect(byUrl.get('https://tezca.mx/leyes/lft')?.lastModified).toBeUndefined();
    expect(byUrl.get('https://tezca.mx/terminos')?.lastModified).toBeUndefined();
    expect(fetchMock).toHaveBeenCalledTimes(1);
    expect(String((fetchMock.mock.calls[0] as unknown[])[0])).toMatch(/\/law-index\/$/);
  });

  // fetch is stubbed, no host is called.
  it('still publishes the static routes, and logs the missing laws, when the API is down', async () => {
    vi.useFakeTimers({ toFake: ['setTimeout', 'clearTimeout', 'Date'] });
    vi.stubGlobal(
      'fetch',
      vi.fn(async () => new Response('unavailable', { status: 503 })),
    );
    const pending = sitemap();
    await vi.advanceTimersByTimeAsync(REQUEST_BUDGET_MS);
    const urls = (await pending).map((entry) => entry.url);
    expect(urls).toContain('https://tezca.mx/leyes');
    expect(urls.some((url) => url.startsWith('https://tezca.mx/leyes/'))).toBe(false);
    expect(console.error).toHaveBeenCalledWith(
      expect.stringContaining('no complete law inventory yet'),
    );
  });
});
