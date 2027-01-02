import { createHash, randomBytes } from 'node:crypto';
import { NextResponse, type NextRequest } from 'next/server';
import { callbackUrl, CLIENT_ID, JANUA_URL, noStore, setSignInCookie, siteOrigin } from '@/lib/janua-oauth';
import { safeReturnPath, signInUrl } from '@/lib/return-path';

/** GET /api/auth/sso — to Janua's sign-in page (authorization code with PKCE). */
export async function GET(request: NextRequest) {
    const query = request.nextUrl.searchParams;
    const returnPath = safeReturnPath(query.get('redirect'));
    if (!CLIENT_ID) {
        console.error('Sign-in: no Janua client is configured');
        return noStore(NextResponse.redirect(`${siteOrigin(request)}${signInUrl(returnPath)}&error=1`));
    }

    const state = randomBytes(24).toString('base64url');
    const verifier = randomBytes(32).toString('base64url');
    const params = new URLSearchParams({
        client_id: CLIENT_ID,
        redirect_uri: callbackUrl(request),
        response_type: 'code',
        scope: 'openid profile email',
        state,
        code_challenge: createHash('sha256').update(verifier).digest('base64url'),
        code_challenge_method: 'S256',
        ui_locales: query.get('lang') === 'en' ? 'en' : 'es',
    });

    const response = NextResponse.redirect(`${JANUA_URL}/api/v1/oauth/authorize?${params}`);
    setSignInCookie(response, JSON.stringify({ state, verifier, returnPath }));
    return noStore(response);
}
