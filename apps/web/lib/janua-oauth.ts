/**
 * Tezca's side of signing in with Janua, for the routes under `app/api/auth`.
 * Server only: it uses the client's secret.
 */
import type { NextResponse } from 'next/server';

export const JANUA_URL =
    process.env.NEXT_PUBLIC_JANUA_ISSUER_URL || process.env.NEXT_PUBLIC_JANUA_BASE_URL || 'https://auth.madfam.io';
export const CLIENT_ID = process.env.NEXT_PUBLIC_JANUA_PUBLISHABLE_KEY || '';

/** Holds what the return from Janua must match. Lives as long as a slow sign-in. */
export const SIGN_IN_COOKIE = 'tezca-signin';
export const REFRESH_COOKIE = 'tezca-refresh';

const MAX_WAIT_MS = 8_000;
/** As long as Janua's refresh token. Each renewal starts it again. */
const REFRESH_MAX_AGE = 7 * 24 * 60 * 60;

const COOKIE = {
    httpOnly: true,
    secure: process.env.NODE_ENV === 'production',
    path: '/api/auth',
} as const;

/** This site's address. Never read from a header, which the caller writes. */
export function siteOrigin(request: Request): string {
    return process.env.NODE_ENV === 'production'
        ? process.env.NEXT_PUBLIC_SITE_URL || 'https://tezca.mx'
        : new URL(request.url).origin;
}

/** The address registered in Janua for this site. */
export function callbackUrl(request: Request): string {
    return `${siteOrigin(request)}/api/auth/callback`;
}

/** Lax: the browser comes back to us from Janua's site. */
export function setSignInCookie(response: NextResponse, value: string | null) {
    response.cookies.set(SIGN_IN_COOKIE, value ?? '', { ...COOKIE, sameSite: 'lax', maxAge: value ? 1_800 : 0 });
}

/** Strict: only this site's own pages ask for it. */
export function setRefreshCookie(response: NextResponse, value: string | null) {
    response.cookies.set(REFRESH_COOKIE, value ?? '', {
        ...COOKIE,
        sameSite: 'strict',
        maxAge: value ? REFRESH_MAX_AGE : 0,
    });
}

export function noStore<R extends NextResponse>(response: R): R {
    response.headers.set('Cache-Control', 'no-store');
    return response;
}

/** POST to Janua as this client. Throws when there is no answer in time. */
export function askJanua(path: 'token' | 'revoke', fields: Record<string, string>): Promise<Response> {
    return fetch(`${JANUA_URL}/api/v1/oauth/${path}`, {
        method: 'POST',
        headers: { 'Content-Type': 'application/x-www-form-urlencoded' },
        body: new URLSearchParams({
            ...fields,
            client_id: CLIENT_ID,
            client_secret: process.env.JANUA_SECRET_KEY || '',
        }),
        cache: 'no-store',
        signal: AbortSignal.timeout(MAX_WAIT_MS),
    });
}
