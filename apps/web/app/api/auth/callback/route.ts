import { NextResponse, type NextRequest } from 'next/server';
import {
    askJanua,
    callbackUrl,
    noStore,
    setRefreshCookie,
    setSignInCookie,
    SIGN_IN_COOKIE,
    siteOrigin,
} from '@/lib/janua-oauth';
import { safeReturnPath, signInUrl } from '@/lib/return-path';

interface PendingSignIn {
    state?: string;
    verifier?: string;
    returnPath?: string;
}

function pendingSignIn(request: NextRequest): PendingSignIn {
    try {
        return JSON.parse(request.cookies.get(SIGN_IN_COOKIE)?.value ?? '') ?? {};
    } catch {
        return {};
    }
}

async function refreshTokenFor(code: string, verifier: string, redirectUri: string): Promise<string | null> {
    try {
        const response = await askJanua('token', {
            grant_type: 'authorization_code',
            code,
            redirect_uri: redirectUri,
            code_verifier: verifier,
        });
        if (response.ok) return (await response.json()).refresh_token || null;
        console.error('Sign-in: Janua refused the code', response.status);
    } catch (err) {
        console.error('Sign-in: no answer from Janua', (err as Error).name);
    }
    return null;
}

/**
 * GET /api/auth/callback — the return from Janua, at the address registered
 * there. Keeps the refresh token in a cookie no script reads, and hands over to
 * the page that finishes the sign-in. Any failure goes back to the sign-in page,
 * with the way to where the person was going.
 */
export async function GET(request: NextRequest) {
    const query = request.nextUrl.searchParams;
    const pending = pendingSignIn(request);
    const returnPath = safeReturnPath(pending.returnPath ?? null);
    const code = query.get('code');

    let refreshToken: string | null = null;
    if (code && pending.state && pending.verifier && pending.state === query.get('state')) {
        refreshToken = await refreshTokenFor(code, pending.verifier, callbackUrl(request));
    } else {
        console.error('Sign-in: the return did not match a sign-in started here');
    }

    const next = refreshToken
        ? `/auth/callback?next=${encodeURIComponent(returnPath)}`
        : `${signInUrl(returnPath)}&error=1`;
    const response = NextResponse.redirect(`${siteOrigin(request)}${next}`);
    setSignInCookie(response, null);
    if (refreshToken) setRefreshCookie(response, refreshToken);
    return noStore(response);
}
