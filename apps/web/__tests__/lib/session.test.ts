import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest';

const jwt = (claims: object) => `h.${btoa(JSON.stringify(claims))}.s`;
const expiringIn = (seconds: number) => jwt({ sub: 'person-1', exp: Math.floor(Date.now() / 1000) + seconds });
const answer = (status: number, body: unknown = {}) => new Response(JSON.stringify(body), { status });

/** Each test starts from a page that has just opened. */
let session: typeof import('@/lib/session');

describe('session', () => {
    beforeEach(async () => {
        localStorage.clear();
        vi.resetModules();
        vi.stubGlobal('fetch', vi.fn());
        session = await import('@/lib/session');
    });

    afterEach(() => {
        vi.useRealTimers();
        vi.unstubAllGlobals();
    });

    it('sends an expired token to nobody', async () => {
        const { getAuthToken } = await import('@/lib/auth-token');
        localStorage.setItem('janua_token', expiringIn(-1));
        expect(getAuthToken()).toBeNull();
        expect(session.sessionStatus()).toBe('checking');
        localStorage.setItem('janua_token', expiringIn(60));
        expect(getAuthToken()).not.toBeNull();
        expect(session.sessionStatus()).toBe('signed-in');
    });

    it('reads a name with accents', async () => {
        const { readClaims } = await import('@/lib/auth-token');
        const payload = btoa(String.fromCharCode(...new TextEncoder().encode(JSON.stringify({ name: 'Ñandú' }))));
        expect(readClaims(`h.${payload}.s`)?.name).toBe('Ñandú');
    });

    it('makes one request for calls made together, and tells the page', async () => {
        const token = expiringIn(3600);
        vi.mocked(fetch).mockResolvedValue(answer(200, { access_token: token }));
        const changed = vi.fn();
        const stop = session.onSessionChange(changed);
        expect(await Promise.all([session.renewSession(), session.renewSession()])).toEqual([true, true]);
        expect(fetch).toHaveBeenCalledTimes(1);
        expect(localStorage.getItem('janua_token')).toBe(token);
        expect(changed).toHaveBeenCalled();
        stop();
    });

    it('signs out when the session was refused', async () => {
        localStorage.setItem('janua_token', expiringIn(60));
        vi.mocked(fetch).mockResolvedValue(answer(401));
        expect(await session.renewSession()).toBe(false);
        expect(session.sessionStatus()).toBe('signed-out');
    });

    it.each([
        ['is down', () => Promise.resolve(answer(503))],
        ['does not answer', () => Promise.reject(new Error('timeout'))],
    ])('keeps a session that is still good when the server %s', async (_, reply) => {
        const token = expiringIn(60);
        localStorage.setItem('janua_token', token);
        vi.mocked(fetch).mockImplementation(reply);
        expect(await session.renewSession()).toBe(false);
        expect(localStorage.getItem('janua_token')).toBe(token);
        expect(session.sessionStatus()).toBe('signed-in');
    });

    it('does not wait for ever when an expired session cannot be renewed', async () => {
        localStorage.setItem('janua_token', expiringIn(-1));
        vi.mocked(fetch).mockRejectedValue(new Error('timeout'));
        await session.renewSession();
        expect(session.sessionStatus()).toBe('signed-out');
    });

    it('renews before the token expires, and not earlier', async () => {
        vi.useFakeTimers();
        localStorage.setItem('janua_token', expiringIn(600));
        vi.mocked(fetch).mockImplementation(async () => answer(200, { access_token: expiringIn(600) }));
        const stop = session.keepSessionFresh();
        await vi.advanceTimersByTimeAsync(7 * 60_000);
        expect(fetch).not.toHaveBeenCalled();
        await vi.advanceTimersByTimeAsync(2 * 60_000);
        expect(fetch).toHaveBeenCalledTimes(1);
        expect(session.sessionStatus()).toBe('signed-in');
        stop();
    });

    it('asks nothing for a reader who is not signed in', async () => {
        vi.useFakeTimers();
        const stop = session.keepSessionFresh();
        document.dispatchEvent(new Event('visibilitychange'));
        await vi.advanceTimersByTimeAsync(600_000);
        expect(fetch).not.toHaveBeenCalled();
        stop();
    });

    it('signs out here even when the server cannot be told', async () => {
        localStorage.setItem('janua_token', expiringIn(60));
        vi.mocked(fetch).mockRejectedValue(new Error('timeout'));
        expect(await session.endSession()).toBe('/');
        expect(session.sessionStatus()).toBe('signed-out');
    });
});
