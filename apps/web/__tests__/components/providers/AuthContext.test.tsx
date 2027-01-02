import { render, screen, act } from '@testing-library/react';
import { describe, it, expect, vi, beforeEach, afterEach } from 'vitest';

import { AuthProvider, useAuth } from '@/components/providers/AuthContext';
import { renewSession } from '@/lib/session';

/** Helper component that displays auth state for test assertions. */
function AuthDisplay() {
    const auth = useAuth();
    return (
        <div>
            <span data-testid="checking">{String(auth.isChecking)}</span>
            <span data-testid="authenticated">{String(auth.isAuthenticated)}</span>
            <span data-testid="tier">{auth.tier}</span>
            <span data-testid="userId">{auth.userId ?? 'null'}</span>
            <span data-testid="email">{auth.email ?? 'null'}</span>
            <span data-testid="name">{auth.name ?? 'null'}</span>
            <button data-testid="sign-out" onClick={auth.signOut}>
                Sign out
            </button>
        </div>
    );
}

/** Create a base64-encoded JWT payload (header.payload.signature). */
function makeJwt(payload: Record<string, unknown>): string {
    const header = btoa(JSON.stringify({ alg: 'HS256', typ: 'JWT' }));
    const body = btoa(JSON.stringify(payload));
    return `${header}.${body}.fakesig`;
}

/** What `lib/session.ts` keeps for a person signed in (synthetic). */
function signIn(claims: Record<string, unknown>) {
    localStorage.setItem('janua_token', makeJwt(claims));
}

describe('AuthContext', () => {
    const originalLocation = window.location;

    beforeEach(() => {
        vi.clearAllMocks();
        document.cookie = 'janua_token=; expires=Thu, 01 Jan 1970 00:00:00 GMT';
        localStorage.removeItem('janua_token');
        vi.stubGlobal('fetch', vi.fn().mockResolvedValue(new Response('{}', { status: 200 })));
    });

    afterEach(() => {
        vi.unstubAllGlobals();
        Object.defineProperty(window, 'location', {
            writable: true,
            value: originalLocation,
        });
    });

    // ---------------------------------------------------------------
    // 1. Default unauthenticated state
    // ---------------------------------------------------------------
    it('provides default unauthenticated state', () => {
        render(
            <AuthProvider>
                <AuthDisplay />
            </AuthProvider>,
        );

        expect(screen.getByTestId('authenticated').textContent).toBe('false');
        expect(screen.getByTestId('tier').textContent).toBe('anon');
        expect(screen.getByTestId('userId').textContent).toBe('null');
    });

    // ---------------------------------------------------------------
    // 2. Provider renders children
    // ---------------------------------------------------------------
    it('renders children correctly', () => {
        render(
            <AuthProvider>
                <span data-testid="child">Hello</span>
            </AuthProvider>,
        );

        expect(screen.getByTestId('child').textContent).toBe('Hello');
    });

    // ---------------------------------------------------------------
    // 3. Authenticated via Janua
    // ---------------------------------------------------------------
    it('reads the person from the access token', () => {
        signIn({
            sub: 'user-123',
            email: 'user@tezca.mx',
            name: 'Test User',
            tezca_tier: 'academic',
        });

        render(
            <AuthProvider>
                <AuthDisplay />
            </AuthProvider>,
        );

        expect(screen.getByTestId('authenticated').textContent).toBe('true');
        expect(screen.getByTestId('tier').textContent).toBe('academic');
        expect(screen.getByTestId('userId').textContent).toBe('user-123');
        expect(screen.getByTestId('email').textContent).toBe('user@tezca.mx');
        expect(screen.getByTestId('name').textContent).toBe('Test User');
    });

    // ---------------------------------------------------------------
    // 4. Catalog 'free' is the signed-in free tier
    // ---------------------------------------------------------------
    it('maps tezca_tier "free" to "free_member"', () => {
        signIn({ sub: 'u1', tezca_tier: 'free' });

        render(
            <AuthProvider>
                <AuthDisplay />
            </AuthProvider>,
        );

        expect(screen.getByTestId('tier').textContent).toBe('free_member');
    });

    // ---------------------------------------------------------------
    // 5. Tier normalization: 'premium' -> 'academic'
    // ---------------------------------------------------------------
    it('normalizes "premium" tier to "academic"', () => {
        signIn({ sub: 'u2', tezca_tier: 'premium' });

        render(
            <AuthProvider>
                <AuthDisplay />
            </AuthProvider>,
        );

        expect(screen.getByTestId('tier').textContent).toBe('academic');
    });

    // ---------------------------------------------------------------
    // 6. Tier normalization: 'enterprise' -> 'academic'
    // ---------------------------------------------------------------
    it('normalizes "enterprise" tier to "academic"', () => {
        signIn({ sub: 'u3', tezca_tier: 'enterprise' });

        render(
            <AuthProvider>
                <AuthDisplay />
            </AuthProvider>,
        );

        expect(screen.getByTestId('tier').textContent).toBe('academic');
    });

    // ---------------------------------------------------------------
    // 7. Tier normalization: 'internal' -> 'madfam'
    // ---------------------------------------------------------------
    it('normalizes "internal" tier to "madfam"', () => {
        signIn({ sub: 'u4', tezca_tier: 'internal' });

        render(
            <AuthProvider>
                <AuthDisplay />
            </AuthProvider>,
        );

        expect(screen.getByTestId('tier').textContent).toBe('madfam');
    });

    // ---------------------------------------------------------------
    // 8. Unknown tier defaults to 'free_member'
    // ---------------------------------------------------------------
    it('defaults unknown tier to "free_member"', () => {
        signIn({ sub: 'u5', tezca_tier: 'garbage_value' });

        render(
            <AuthProvider>
                <AuthDisplay />
            </AuthProvider>,
        );

        expect(screen.getByTestId('tier').textContent).toBe('free_member');
    });

    // ---------------------------------------------------------------
    // 9. Fallback to JWT cookie when Janua is not authenticated
    // ---------------------------------------------------------------
    it('reads auth state from JWT cookie as fallback', () => {
        const token = makeJwt({
            sub: 'cookie-user',
            email: 'cookie@tezca.mx',
            name: 'Cookie User',
            tezca_tier: 'community',
        });
        document.cookie = `janua_token=${encodeURIComponent(token)}`;

        render(
            <AuthProvider>
                <AuthDisplay />
            </AuthProvider>,
        );

        expect(screen.getByTestId('authenticated').textContent).toBe('true');
        expect(screen.getByTestId('tier').textContent).toBe('community');
        expect(screen.getByTestId('userId').textContent).toBe('cookie-user');
    });

    // ---------------------------------------------------------------
    // 10. Fallback to localStorage JWT token
    // ---------------------------------------------------------------
    it('reads auth state from localStorage JWT as fallback', () => {
        const token = makeJwt({
            sub: 'ls-user',
            email: 'ls@tezca.mx',
            tezca_tier: 'academic',
        });
        localStorage.setItem('janua_token', token);

        render(
            <AuthProvider>
                <AuthDisplay />
            </AuthProvider>,
        );

        expect(screen.getByTestId('authenticated').textContent).toBe('true');
        expect(screen.getByTestId('tier').textContent).toBe('academic');
    });

    // ---------------------------------------------------------------
    // 11. Invalid JWT returns unauthenticated
    // ---------------------------------------------------------------
    it('returns unauthenticated for invalid JWT', () => {
        document.cookie = 'janua_token=not-a-jwt';

        render(
            <AuthProvider>
                <AuthDisplay />
            </AuthProvider>,
        );

        expect(screen.getByTestId('authenticated').textContent).toBe('false');
        expect(screen.getByTestId('tier').textContent).toBe('anon');
    });

    // ---------------------------------------------------------------
    // 12. User ID from user_id claim (fallback)
    // ---------------------------------------------------------------
    it('reads user_id claim when sub is not present', () => {
        signIn({ user_id: 'alt-id', tezca_tier: 'essentials' });

        render(
            <AuthProvider>
                <AuthDisplay />
            </AuthProvider>,
        );

        expect(screen.getByTestId('userId').textContent).toBe('alt-id');
    });

    // ---------------------------------------------------------------
    // 13. Name from full_name claim (fallback)
    // ---------------------------------------------------------------
    it('reads full_name claim when name is not present', () => {
        signIn({ sub: 'u6', full_name: 'Full Name User', tezca_tier: 'academic' });

        render(
            <AuthProvider>
                <AuthDisplay />
            </AuthProvider>,
        );

        expect(screen.getByTestId('name').textContent).toBe('Full Name User');
    });

    // ---------------------------------------------------------------
    // 14. useAuth outside provider returns default state
    // ---------------------------------------------------------------
    it('useAuth outside provider returns default unauthenticated state', () => {
        // Render without AuthProvider — useContext returns default
        render(<AuthDisplay />);

        expect(screen.getByTestId('authenticated').textContent).toBe('false');
        expect(screen.getByTestId('tier').textContent).toBe('anon');
    });

    // ---------------------------------------------------------------
    // 15. Ignores the generic plan claim
    // ---------------------------------------------------------------
    it('ignores the generic plan claim', () => {
        signIn({ sub: 'u7', plan: 'community' });

        render(
            <AuthProvider>
                <AuthDisplay />
            </AuthProvider>,
        );

        expect(screen.getByTestId('tier').textContent).toBe('free_member');
    });

    // ---------------------------------------------------------------
    // 16. Another product's paid tier never reads as a Tezca tier
    // ---------------------------------------------------------------
    it('reads another product\'s paid generic tier as free', () => {
        signIn({ sub: 'u8', tier: 'pro', karafiel_tier: 'pro' });

        render(
            <AuthProvider>
                <AuthDisplay />
            </AuthProvider>,
        );

        expect(screen.getByTestId('tier').textContent).toBe('free_member');
    });

    // ---------------------------------------------------------------
    // 17. The JWT cookie fallback ignores the generic tier too
    // ---------------------------------------------------------------
    it('ignores the generic tier in the JWT cookie fallback', () => {
        const token = makeJwt({ sub: 'cookie-user', tier: 'premium' });
        document.cookie = `janua_token=${encodeURIComponent(token)}`;

        render(
            <AuthProvider>
                <AuthDisplay />
            </AuthProvider>,
        );

        expect(screen.getByTestId('authenticated').textContent).toBe('true');
        expect(screen.getByTestId('tier').textContent).toBe('free_member');
    });

    // ---------------------------------------------------------------
    // 18. MADFAM operators keep the madfam tier
    // ---------------------------------------------------------------
    it('keeps tezca_tier "madfam" at the madfam tier', () => {
        signIn({ sub: 'svc', tezca_tier: 'madfam', tier: 'community' });

        render(
            <AuthProvider>
                <AuthDisplay />
            </AuthProvider>,
        );

        expect(screen.getByTestId('tier').textContent).toBe('madfam');
    });

    // ---------------------------------------------------------------
    // 19. The plan changes without a new sign-in
    // ---------------------------------------------------------------
    it('shows the new plan as soon as the session is renewed', async () => {
        signIn({ sub: 'buyer', tezca_tier: 'free' });
        render(<AuthProvider><AuthDisplay /></AuthProvider>);
        expect(screen.getByTestId('tier').textContent).toBe('free_member');

        const renewed = makeJwt({ sub: 'buyer', tezca_tier: 'academic' });
        vi.mocked(fetch).mockImplementation(async (input) =>
            String(input) === '/api/auth/token'
                ? new Response(JSON.stringify({ access_token: renewed }), { status: 200 })
                : new Response('{}', { status: 200 }),
        );
        await act(async () => { await renewSession(); });
        expect(screen.getByTestId('tier').textContent).toBe('academic');
    });

    // ---------------------------------------------------------------
    // 20. An expired session is being checked, not signed out
    // ---------------------------------------------------------------
    it('is checking while an expired token is renewed, then signed out if refused', async () => {
        let answer!: (r: Response) => void;
        vi.mocked(fetch).mockReturnValue(new Promise((resolve) => { answer = resolve; }));
        signIn({ sub: 'late', exp: 1 });
        render(<AuthProvider><AuthDisplay /></AuthProvider>);
        expect(screen.getByTestId('checking').textContent).toBe('true');
        expect(screen.getByTestId('authenticated').textContent).toBe('false');

        await act(async () => { answer(new Response('{}', { status: 401 })); });
        expect(screen.getByTestId('checking').textContent).toBe('false');
        expect(screen.getByTestId('authenticated').textContent).toBe('false');
        expect(localStorage.getItem('janua_token')).toBeNull();
    });

    it('asks nobody anything for a reader who is not signed in', async () => {
        render(<AuthProvider><AuthDisplay /></AuthProvider>);
        await act(async () => { await new Promise((r) => setTimeout(r, 20)); });
        expect(screen.getByTestId('checking').textContent).toBe('false');
        expect(fetch).not.toHaveBeenCalled();
    });
});
