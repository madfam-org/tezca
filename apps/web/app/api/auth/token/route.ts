import { NextResponse, type NextRequest } from 'next/server';
import { askJanua, noStore, REFRESH_COOKIE, setRefreshCookie } from '@/lib/janua-oauth';

/** Nobody is signed in, or Janua ended the session. */
function signedOut() {
    const response = NextResponse.json({ error: 'signed_out' }, { status: 401 });
    setRefreshCookie(response, null);
    return noStore(response);
}

/**
 * POST /api/auth/token — a new access token for the person whose refresh token
 * is in the cookie. Janua reads their plan again each time.
 *
 * 401 means signed out. 503 means Janua did not say, so the cookie stays.
 */
export async function POST(request: NextRequest) {
    const refreshToken = request.cookies.get(REFRESH_COOKIE)?.value;
    if (!refreshToken) return signedOut();

    try {
        const answer = await askJanua('token', { grant_type: 'refresh_token', refresh_token: refreshToken });
        if (answer.ok) {
            const tokens = await answer.json();
            const response = NextResponse.json({ access_token: tokens.access_token });
            setRefreshCookie(response, tokens.refresh_token || refreshToken);
            return noStore(response);
        }
        // 400 is the person's token refused. 401 is this site's own client
        // refused, which says nothing about the person.
        if (answer.status === 400) return signedOut();
        console.error('Session renewal: Janua answered', answer.status);
    } catch (err) {
        console.error('Session renewal: no answer from Janua', (err as Error).name);
    }
    return noStore(NextResponse.json({ error: 'unavailable' }, { status: 503 }));
}
