/**
 * The session of the person signed in, in this browser.
 *
 * Signing in happens on Janua's own page (`/api/auth/sso`), because that is
 * what gives a token Tezca's API accepts. The long-lived refresh token stays in
 * a cookie no script can read; `/api/auth/token` trades it for an access token,
 * which names the person and their Tezca plan and is kept here.
 */
import { getAuthToken, msLeft, storedToken, TOKEN_KEY } from './auth-token';

export type SessionStatus = 'checking' | 'signed-in' | 'signed-out';

const TOKEN_URL = '/api/auth/token';
const SIGN_OUT_URL = '/api/auth/signout';
/** Nobody waits for the sign-in server longer than this. */
const MAX_WAIT_MS = 10_000;
const CHECK_EVERY_MS = 60_000;
/** Renewed this long before it expires. More than one check, so none misses it. */
const RENEW_BEFORE_MS = 2.5 * CHECK_EVERY_MS;
/** What the sign-up form's library leaves behind. Its tokens are not for Tezca's API. */
const SDK_KEYS = ['janua_access_token', 'janua_refresh_token', 'janua_token_expires_at'];

const listeners = new Set<() => void>();
let renewal: Promise<boolean> | null = null;
/** The last try could not reach the server, so an expired token is not being renewed. */
let unreachable = false;

function notify() {
    listeners.forEach((listener) => listener());
}

function store(token: string | null) {
    try {
        if (token) localStorage.setItem(TOKEN_KEY, token);
        else localStorage.removeItem(TOKEN_KEY);
    } catch {
        // Storage is blocked: the person stays signed out on this site.
    }
}

export function onSessionChange(listener: () => void): () => void {
    listeners.add(listener);
    window.addEventListener('storage', listener); // another tab signed in or out
    return () => {
        listeners.delete(listener);
        window.removeEventListener('storage', listener);
    };
}

export function sessionStatus(): SessionStatus {
    if (getAuthToken()) return 'signed-in';
    return storedToken() && !unreachable ? 'checking' : 'signed-out';
}

async function requestToken(): Promise<boolean> {
    try {
        const response = await fetch(TOKEN_URL, {
            method: 'POST',
            signal: AbortSignal.timeout(MAX_WAIT_MS),
        });
        if (response.status === 200) {
            store((await response.json()).access_token);
            unreachable = false;
            return true;
        }
        if (response.status === 401) {
            store(null);
            unreachable = false;
            return false;
        }
    } catch {
        // No answer. Same as an answer that settles nothing: try again later.
    }
    unreachable = true;
    return false;
}

/**
 * Get a new access token, which carries the plan the person has now. True when
 * there is one. Calls made at the same time share one request.
 */
export function renewSession(): Promise<boolean> {
    renewal ??= requestToken().finally(() => {
        renewal = null;
        notify();
    });
    return renewal;
}

/** Keep the session of a signed-in person alive. Asks nothing for anyone else. */
export function keepSessionFresh(): () => void {
    const check = () => {
        const token = storedToken();
        if (token && msLeft(token) < RENEW_BEFORE_MS) void renewSession();
    };
    const onVisible = () => {
        if (document.visibilityState === 'visible') check();
    };
    forgetSignUpTokens();
    check();
    const timer = setInterval(check, CHECK_EVERY_MS);
    document.addEventListener('visibilitychange', onVisible);
    return () => {
        clearInterval(timer);
        document.removeEventListener('visibilitychange', onVisible);
    };
}

export function forgetSignUpTokens() {
    try {
        SDK_KEYS.forEach((key) => localStorage.removeItem(key));
    } catch {
        // Storage is blocked: nothing was kept.
    }
}

/** Sign out here and in Janua, and say where the browser goes next. */
export async function endSession(): Promise<string> {
    store(null);
    notify();
    try {
        const response = await fetch(SIGN_OUT_URL, {
            method: 'POST',
            signal: AbortSignal.timeout(MAX_WAIT_MS),
        });
        return (await response.json()).next || '/';
    } catch {
        return '/';
    }
}

/** Where a button to sign in goes. Janua's page speaks Spanish and English. */
export function ssoUrl(returnPath: string, lang: string): string {
    const params = new URLSearchParams({ redirect: returnPath, lang: lang === 'en' ? 'en' : 'es' });
    return `/api/auth/sso?${params}`;
}
