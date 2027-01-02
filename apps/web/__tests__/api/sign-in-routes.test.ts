// @vitest-environment node
import { createHash } from 'node:crypto';
import { NextRequest } from 'next/server';
import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest';

const SITE = 'https://tezca.mx';
type Route = { GET?: (r: NextRequest) => Promise<Response>; POST?: (r: NextRequest) => Promise<Response> };
const ROUTES = {
    sso: () => import('@/app/api/auth/sso/route'),
    callback: () => import('@/app/api/auth/callback/route'),
    token: () => import('@/app/api/auth/token/route'),
    rest: () => import('@/app/api/auth/[...janua]/route'),
};

/** Call a route as production does, with this site's client configured. */
async function call(name: keyof typeof ROUTES, path: string, { method = 'GET', cookies = {} as Record<string, string> } = {}) {
    const route = (await ROUTES[name]()) as Route;
    const cookie = Object.entries(cookies).map(([k, v]) => `${k}=${encodeURIComponent(v)}`).join('; ');
    // The pod sees its own address, and a caller may write any host header.
    const request = new NextRequest(`http://0.0.0.0:3000${path}`, {
        method,
        headers: { ...(cookie && { cookie }), 'x-forwarded-host': 'evil.example.test' },
    });
    const response = await (method === 'GET' ? route.GET! : route.POST!)(request);
    const set = Object.fromEntries(
        response.headers.getSetCookie().map((line) => {
            const [pair, ...attributes] = line.split('; ');
            const at = pair.indexOf('=');
            return [pair.slice(0, at), { value: decodeURIComponent(pair.slice(at + 1)), attributes }];
        }),
    );
    return { response, set, location: response.headers.get('location') };
}

const janua = vi.fn<typeof fetch>();
const sent = () => new URLSearchParams(String(janua.mock.calls[0][1]?.body));
const answer = (status: number, body: unknown = {}) => new Response(JSON.stringify(body), { status });

beforeEach(() => {
    vi.resetModules();
    vi.stubEnv('NODE_ENV', 'production');
    vi.stubEnv('NEXT_PUBLIC_SITE_URL', SITE);
    vi.stubEnv('NEXT_PUBLIC_JANUA_ISSUER_URL', 'https://auth.example.test');
    vi.stubEnv('NEXT_PUBLIC_JANUA_PUBLISHABLE_KEY', 'client-synthetic');
    vi.stubEnv('JANUA_SECRET_KEY', 'secret-synthetic');
    vi.stubGlobal('fetch', janua.mockReset());
    vi.spyOn(console, 'error').mockImplementation(() => {});
});

afterEach(() => {
    vi.unstubAllEnvs();
    vi.unstubAllGlobals();
    vi.restoreAllMocks();
});

describe('GET /api/auth/sso', () => {
    it('goes to Janua with the registered address, and keeps what the return must match', async () => {
        const { response, set, location } = await call('sso', '/api/auth/sso?redirect=/cuenta/billing&lang=en');
        const url = new URL(location!);
        expect(url.origin + url.pathname).toBe('https://auth.example.test/api/v1/oauth/authorize');
        expect(url.searchParams.get('redirect_uri')).toBe(`${SITE}/api/auth/callback`);
        expect(url.searchParams.get('client_id')).toBe('client-synthetic');
        expect(url.searchParams.get('ui_locales')).toBe('en');
        expect(location).not.toContain('secret-synthetic');

        const kept = JSON.parse(set['tezca-signin'].value);
        expect(kept).toMatchObject({ state: url.searchParams.get('state'), returnPath: '/cuenta/billing' });
        expect(url.searchParams.get('code_challenge')).toBe(
            createHash('sha256').update(kept.verifier).digest('base64url'),
        );
        expect(set['tezca-signin'].attributes).toEqual(expect.arrayContaining(['HttpOnly', 'Secure', 'SameSite=lax']));
        expect(response.headers.get('cache-control')).toBe('no-store');
    });

    it.each(['https://evil.example.test', '//evil.example.test'])('never returns to another site: %s', async (to) => {
        const { set } = await call('sso', `/api/auth/sso?redirect=${encodeURIComponent(to)}`);
        expect(JSON.parse(set['tezca-signin'].value).returnPath).toBe('/cuenta');
    });
});

describe('GET /api/auth/callback', () => {
    const started = { 'tezca-signin': JSON.stringify({ state: 's1', verifier: 'v1', returnPath: '/cuenta/notas' }) };

    it('exchanges the code and keeps the refresh token where no script reads it', async () => {
        janua.mockResolvedValue(answer(200, { access_token: 'access-1', refresh_token: 'refresh-1' }));
        const { set, location } = await call('callback', '/api/auth/callback?code=c1&state=s1', { cookies: started });

        expect(janua.mock.calls[0][0]).toBe('https://auth.example.test/api/v1/oauth/token');
        expect(Object.fromEntries(sent())).toEqual({
            grant_type: 'authorization_code',
            code: 'c1',
            redirect_uri: `${SITE}/api/auth/callback`,
            code_verifier: 'v1',
            client_id: 'client-synthetic',
            client_secret: 'secret-synthetic',
        });
        expect(location).toBe(`${SITE}/auth/callback?next=%2Fcuenta%2Fnotas`);
        expect(set['tezca-refresh'].value).toBe('refresh-1');
        expect(set['tezca-refresh'].attributes).toEqual(
            expect.arrayContaining(['HttpOnly', 'Secure', 'SameSite=strict', 'Path=/api/auth']),
        );
        expect(set['tezca-signin'].value).toBe('');
    });

    it.each([
        ['another state', '?code=c1&state=other', started],
        ['no sign-in started here', '?code=c1&state=s1', {}],
        ['a refusal by Janua', '?error=access_denied&state=s1', started],
        ['a cookie that cannot be read', '?code=c1&state=s1', { 'tezca-signin': '{' }],
    ])('goes back to the sign-in page after %s, and asks Janua nothing', async (_, query, cookies) => {
        const { set, location } = await call('callback', `/api/auth/callback${query}`, { cookies });
        expect(janua).not.toHaveBeenCalled();
        expect(location).toMatch(/^https:\/\/tezca\.mx\/login\?redirect=.*&error=1$/);
        expect(set['tezca-refresh']).toBeUndefined();
    });

    it.each([
        ['refuses the code', () => Promise.resolve(answer(400))],
        ['does not answer', () => Promise.reject(new Error('timeout'))],
    ])('goes back to the sign-in page when Janua %s', async (_, reply) => {
        janua.mockImplementation(reply);
        const { set, location } = await call('callback', '/api/auth/callback?code=c1&state=s1', { cookies: started });
        expect(location).toBe(`${SITE}/login?redirect=%2Fcuenta%2Fnotas&error=1`);
        expect(set['tezca-refresh']).toBeUndefined();
    });
});

describe('POST /api/auth/token', () => {
    const renew = (cookies: Record<string, string> = { 'tezca-refresh': 'refresh-1' }) =>
        call('token', '/api/auth/token', { method: 'POST', cookies });

    it('gives the page an access token and never the refresh token', async () => {
        janua.mockResolvedValue(answer(200, { access_token: 'access-2', refresh_token: 'refresh-2' }));
        const { response, set } = await renew();
        expect(await response.json()).toEqual({ access_token: 'access-2' });
        expect(sent().get('refresh_token')).toBe('refresh-1');
        expect(set['tezca-refresh'].value).toBe('refresh-2');
        expect(response.headers.get('cache-control')).toBe('no-store');
    });

    it('answers 401 without asking Janua when nobody is signed in', async () => {
        const { response } = await renew({});
        expect(response.status).toBe(401);
        expect(janua).not.toHaveBeenCalled();
    });

    it('signs out when Janua refuses the session', async () => {
        janua.mockResolvedValue(answer(400));
        const { response, set } = await renew();
        expect(response.status).toBe(401);
        expect(set['tezca-refresh'].value).toBe('');
    });

    it.each([
        ['refuses this site’s own client', () => Promise.resolve(answer(401))],
        ['limits the calls', () => Promise.resolve(answer(429))],
        ['fails', () => Promise.resolve(answer(503))],
        ['does not answer', () => Promise.reject(new Error('timeout'))],
    ])('signs nobody out when Janua %s', async (_, reply) => {
        janua.mockImplementation(reply);
        const { response, set } = await renew();
        expect(response.status).toBe(503);
        expect(set['tezca-refresh']).toBeUndefined();
    });
});

describe('POST /api/auth/signout', () => {
    const leave = (cookies = {}) => call('rest', '/api/auth/signout', { method: 'POST', cookies });

    it.each([
        ['', () => Promise.resolve(answer(200))],
        [', even when Janua does not answer', () => Promise.reject(new Error('timeout'))],
    ])('ends the session here and says how to end it in Janua%s', async (_, reply) => {
        janua.mockImplementation(reply);
        const { response, set } = await leave({ 'tezca-refresh': 'refresh-1' });
        expect(janua.mock.calls[0][0]).toBe('https://auth.example.test/api/v1/oauth/revoke');
        expect(sent().get('token')).toBe('refresh-1');
        expect(set['tezca-refresh'].value).toBe('');
        const next = new URL((await response.json()).next);
        expect(next.origin + next.pathname).toBe('https://auth.example.test/logout');
        expect(next.searchParams.get('post_logout_redirect_uri')).toBe(`${SITE}/`);
    });

    it('goes home when there was no session', async () => {
        const { response } = await leave();
        expect(await response.json()).toEqual({ next: '/' });
        expect(janua).not.toHaveBeenCalled();
    });

    it('answers 404 to any other address', async () => {
        expect((await call('rest', '/api/auth/session')).response.status).toBe(404);
        expect((await call('rest', '/api/auth/other', { method: 'POST' })).response.status).toBe(404);
    });
});
