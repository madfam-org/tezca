import { NextRequest } from "next/server";
import { readSessionCookie, SESSION_COOKIE } from "./lib/session-cookie";
import { createJanuaMiddleware } from '@janua/nextjs/middleware';

const verifySession = createJanuaMiddleware({
    jwtSecret: process.env.JANUA_SECRET_KEY || '',
    publicRoutes: ['/sign-in', '/sign-in/*', '/api/auth/*', '/api/v1/auth/*', '/api/health', '/robots.txt'],
    redirectUrl: '/sign-in',
});

export default function middleware(request: NextRequest) {
    if (request.cookies.get(SESSION_COOKIE)?.value.startsWith("parts-")) {
        // Only adapt the SDK verification input. Downstream handlers receive the original cookies.
        const verificationRequest = new NextRequest(request.url, { headers: request.headers });
        const session = readSessionCookie(request.cookies);
        if (session) verificationRequest.cookies.set(SESSION_COOKIE, session);
        else verificationRequest.cookies.delete(SESSION_COOKIE);
        return verifySession(verificationRequest);
    }
    return verifySession(request);
}

export const config = {
    matcher: [
        '/((?!_next/static|_next/image|favicon.ico|icon.svg|.*\\.(?:svg|png|jpg|jpeg|gif|webp|ico)$).*)',
    ],
};
