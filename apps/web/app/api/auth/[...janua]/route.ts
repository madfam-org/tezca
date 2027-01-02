import { NextResponse, type NextRequest } from 'next/server';
import {
    askJanua,
    CLIENT_ID,
    JANUA_URL,
    noStore,
    REFRESH_COOKIE,
    setRefreshCookie,
    siteOrigin,
} from '@/lib/janua-oauth';

/** Any other address under /api/auth. */
export async function GET() {
    return NextResponse.json({ error: 'Not found' }, { status: 404 });
}

/**
 * POST /api/auth/signout — ends the session here and says where to go to end it
 * in Janua too. Without that, the next person on a shared computer who presses
 * «Iniciar sesión» would enter as the one who left.
 */
export async function POST(request: NextRequest) {
    if (!request.nextUrl.pathname.endsWith('/signout')) return GET();

    const refreshToken = request.cookies.get(REFRESH_COOKIE)?.value;
    if (refreshToken) {
        try {
            await askJanua('revoke', { token: refreshToken, token_type_hint: 'refresh_token' });
        } catch (err) {
            console.error('Sign-out: Janua did not confirm the revocation', (err as Error).name);
        }
    }

    const params = new URLSearchParams({
        client_id: CLIENT_ID,
        post_logout_redirect_uri: `${siteOrigin(request)}/`,
    });
    const response = NextResponse.json({ next: refreshToken && CLIENT_ID ? `${JANUA_URL}/logout?${params}` : '/' });
    setRefreshCookie(response, null);
    return noStore(response);
}
