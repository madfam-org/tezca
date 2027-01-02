import { render } from '@testing-library/react';
import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest';

const pathname = vi.hoisted(() => vi.fn(() => '/busqueda'));
vi.mock('next/navigation', () => ({ usePathname: pathname }));

import { POST } from '@/app/api/visits/route';
import { VisitCounter } from '@/components/VisitCounter';
import { countedPath } from '@/lib/visits';

/** The words a person typed. They must be nowhere in what leaves the page or the server. */
const WORDS = /amparo|laboral/i;
const ENGINE = 'http://umami.test:3000';
const VISITOR = { 'user-agent': 'A browser', 'cf-connecting-ip': '203.0.113.7', 'cf-ipcountry': 'MX' };

const fetchMock = vi.fn();

beforeEach(() => {
    vi.stubEnv('NEXT_PUBLIC_UMAMI_WEBSITE_ID', 'a-site');
    vi.stubEnv('UMAMI_INTERNAL_URL', ENGINE);
    fetchMock.mockReset().mockResolvedValue(new Response('{}'));
    vi.stubGlobal('fetch', fetchMock);
    pathname.mockReturnValue('/busqueda');
    vi.stubGlobal('location', new URL('https://tezca.mx/busqueda?q=amparo+laboral'));
    vi.spyOn(document, 'referrer', 'get').mockReturnValue('https://www.google.com/search?q=amparo');
});

afterEach(() => {
    vi.unstubAllEnvs();
    vi.unstubAllGlobals();
    vi.restoreAllMocks();
});

const post = (body: unknown, headers: Record<string, string> = {}) =>
    POST(new Request('https://tezca.mx/api/visits', {
        method: 'POST',
        headers: { ...VISITOR, ...headers },
        body: typeof body === 'string' ? body : JSON.stringify(body),
    }));

describe('the notice says: «No registra lo que usted busca»', () => {
    it('the search page sends its path and the site before it, without the words', () => {
        render(<VisitCounter />);
        const [address, init] = fetchMock.mock.calls[0];
        expect(address).toBe('/api/visits');
        expect(JSON.parse(init.body)).toMatchObject({ path: '/busqueda', from: 'https://www.google.com/' });
        expect(init.body).not.toMatch(WORDS);
    });

    it('the server passes on no words, wherever a page puts them', async () => {
        await post({
            path: '/busqueda?q=amparo#laboral',
            from: 'https://www.google.com/search?q=amparo',
            title: 'Resultados de amparo',
            language: 'amparo laboral',
            screen: 'amparo',
            name: 'search',
            data: { q: 'amparo' },
        });
        const [address, init] = fetchMock.mock.calls[0];
        expect(String(address)).toBe(`${ENGINE}/api/send`);
        expect(init.body).not.toMatch(WORDS);
        expect(JSON.parse(init.body)).toEqual({
            type: 'event',
            payload: { website: 'a-site', hostname: 'tezca.mx', url: '/busqueda', referrer: 'https://www.google.com/' },
        });
    });
});

describe('the rest of what the notice says', () => {
    it('records the screen, the language and the country, and the address is not in the record', async () => {
        await post({ path: '/leyes/cpeum', screen: '1440x900', language: 'es-MX' });
        const { body, headers } = fetchMock.mock.calls[0][1];
        expect(JSON.parse(body).payload).toMatchObject({ url: '/leyes/cpeum', screen: '1440x900', language: 'es-MX' });
        expect(body).not.toContain('203.0.113.7');
        expect(headers.get('cf-ipcountry')).toBe('MX');
    });

    it('always says a country, so that Umami does not look up the city', async () => {
        await post({ path: '/' }, { 'cf-ipcountry': '' });
        expect(fetchMock.mock.calls[0][1].headers.get('cf-ipcountry')).toBe('XX');
    });

    it('stores nothing in the browser', () => {
        const stored = vi.spyOn(Storage.prototype, 'setItem');
        const cookies = document.cookie;
        render(<VisitCounter />);
        expect(fetchMock).toHaveBeenCalledOnce();
        expect(stored).not.toHaveBeenCalled();
        expect(document.cookie).toBe(cookies);
    });

    it.each(['doNotTrack', 'globalPrivacyControl'])('does not count a browser with %s on', (signal) => {
        vi.stubGlobal('navigator', { language: 'es', [signal]: signal === 'doNotTrack' ? '1' : true });
        render(<VisitCounter />);
        expect(fetchMock).not.toHaveBeenCalled();
    });

    it.each(['dnt', 'sec-gpc'])('nor one whose request says it in %s', async (header) => {
        expect((await post({ path: '/' }, { [header]: '1' })).status).toBe(204);
        expect(fetchMock).not.toHaveBeenCalled();
    });
});

describe('what is counted', () => {
    it('is each page once, and only the first has a site it comes from', () => {
        const { rerender } = render(<VisitCounter />);
        pathname.mockReturnValue('/leyes/cpeum');
        rerender(<VisitCounter />);
        const sent = fetchMock.mock.calls.map(([, init]) => JSON.parse(init.body));
        expect(sent.map((v) => [v.path, v.from])).toEqual([['/busqueda', 'https://www.google.com/'], ['/leyes/cpeum', undefined]]);
    });

    it('is neither the account nor the office tools, nor another site', () => {
        for (const path of ['/cuenta', '/cuenta/alertas', '/admin', '/auth/callback?code=1', '//other.site/x', 'leyes']) {
            expect(countedPath(path)).toBeNull();
        }
        expect(countedPath('/leyes/cpeum')).toBe('/leyes/cpeum');
    });

    it.each(['NEXT_PUBLIC_UMAMI_WEBSITE_ID', 'UMAMI_INTERNAL_URL'])('is nothing while %s is not set', async (name) => {
        vi.stubEnv(name, '');
        expect((await post({ path: '/' })).status).toBe(404);
        expect(fetchMock).not.toHaveBeenCalled();
    });

    it('is nothing in a build without the id', () => {
        vi.stubEnv('NEXT_PUBLIC_UMAMI_WEBSITE_ID', '');
        render(<VisitCounter />);
        expect(fetchMock).not.toHaveBeenCalled();
    });

    it('refuses what is not a visit, and never fails a page when Umami is away', async () => {
        for (const body of ['', 'null', '{', '{"path":7}', JSON.stringify({ path: '/', x: 'x'.repeat(3000) })]) {
            expect((await post(body)).status).toBe(400);
        }
        fetchMock.mockRejectedValue(new Error('away'));
        expect((await post({ path: '/' })).status).toBe(204);
    });
});
