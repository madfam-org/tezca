import { act, render, screen, waitFor } from '@testing-library/react';
import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest';

// The guard's bug lived between the page and the real provider, so this suite
// loads the installed @janua/nextjs (vitest aliases it to a stub elsewhere).
vi.mock('@janua/nextjs', async () => {
    const { createRequire } = await import('node:module');
    const cjsEntry = createRequire(import.meta.url).resolve('@janua/nextjs');
    return import(/* @vite-ignore */ cjsEntry.replace(/index\.js$/, 'index.mjs'));
});

const nav = vi.hoisted(() => ({ replace: vi.fn(), path: '/cuenta/billing' }));
vi.mock('next/navigation', () => ({
    useRouter: () => ({ replace: nav.replace, push: vi.fn() }),
    usePathname: () => nav.path,
    useSearchParams: () => new URLSearchParams(),
}));
vi.mock('@/lib/config', () => ({ MONETIZATION_ENABLED: true }));
vi.mock('@/components/providers/LanguageContext', () => ({
    useLang: () => ({ lang: 'es' as const, setLang: vi.fn() }),
}));
vi.mock('@/lib/analytics/posthog', () => ({
    trackEvent: vi.fn(),
    identifyUser: vi.fn(),
    resetUser: vi.fn(),
}));

import { JanuaProvider } from '@/lib/janua';
import { AuthProvider } from '@/components/providers/AuthContext';
import CuentaLayout from '@/app/cuenta/layout';
import BillingPage from '@/app/cuenta/billing/page';
import CuentaPage from '@/app/cuenta/page';

const CONFIG = { baseURL: 'https://auth.example.test', apiKey: 'pk_test_synthetic', autoRefreshTokens: false };
const PERSON = { id: 'person-1', sub: 'person-1', email: 'person@example.test', tezca_tier: 'essentials' };

const json = (status: number, body: unknown) =>
    new Response(JSON.stringify(body), { status, headers: { 'content-type': 'application/json' } });

/** Answers `/auth/me` only when the test says so, like a real network. */
function heldIdentity() {
    let answer!: (r: Response) => void;
    const held = new Promise<Response>((resolve) => { answer = resolve; });
    vi.stubGlobal('fetch', vi.fn((input: RequestInfo | URL) =>
        String(input instanceof Request ? input.url : input).includes('/auth/me')
            ? held.then((r) => r.clone())
            : Promise.resolve(json(401, { detail: 'Not authenticated' })),
    ));
    return answer;
}

function open(page: React.ReactElement, path: string) {
    nav.path = path;
    window.history.replaceState({}, '', path);
    return render(
        <JanuaProvider config={CONFIG}>
            <AuthProvider><CuentaLayout>{page}</CuentaLayout></AuthProvider>
        </JanuaProvider>,
    );
}

/** What a sign-in leaves in the browser (synthetic values). */
function storeSession() {
    localStorage.setItem('janua_access_token', 'synthetic');
    localStorage.setItem('janua_refresh_token', 'synthetic');
}

/** The 0.1.6 provider does not catch a refused session. Keep that out of the run's result. */
function expectProviderRejection() {
    const others = process.listeners('unhandledRejection');
    process.removeAllListeners('unhandledRejection');
    process.on('unhandledRejection', () => {});
    return () => {
        process.removeAllListeners('unhandledRejection');
        others.forEach((l) => process.on('unhandledRejection', l));
    };
}

/** jsdom reports a full-page navigation as an error instead of making it. */
let consoleError: ReturnType<typeof vi.spyOn>;
const leftThePage = () =>
    nav.replace.mock.calls.length > 0 ||
    consoleError.mock.calls.some((args: unknown[]) => /navigation/i.test(args.map(String).join(' ')));

describe.each([
    ['/cuenta/notas', <p key="n">Mis notas</p>, 'Mis notas'],
    ['/cuenta', <CuentaPage key="c" />, 'person@example.test'],
    ['/cuenta/billing', <BillingPage key="b" />, 'Abrir portal de cliente'],
])('opening %s directly', (path, page, ownText) => {
    beforeEach(() => {
        nav.replace.mockReset();
        localStorage.clear();
        consoleError = vi.spyOn(console, 'error').mockImplementation(() => {});
    });

    afterEach(() => {
        vi.useRealTimers();
        vi.unstubAllGlobals();
        vi.restoreAllMocks();
    });

    it('keeps a signed-in person there while Janua is still answering, and after', async () => {
        storeSession();
        const answer = heldIdentity();
        open(page, path);
        await act(async () => { await new Promise((r) => setTimeout(r, 50)); });
        expect(screen.getByRole('status')).toHaveTextContent('Verificando tu sesión');
        expect(leftThePage()).toBe(false);

        await act(async () => { answer(json(200, PERSON)); });
        await waitFor(() => expect(screen.getAllByText(ownText).length).toBeGreaterThan(0));
        expect(leftThePage()).toBe(false);
    });

    it('sends a person with no session to sign in at once, with the way back', async () => {
        heldIdentity(); // Janua has not answered, and need not
        open(page, `${path}?plan=essentials`);
        await waitFor(() =>
            expect(nav.replace).toHaveBeenCalledWith(
                `/login?redirect=${encodeURIComponent(`${path}?plan=essentials`)}`,
            ),
        );
        expect(nav.replace).toHaveBeenCalledTimes(1);
        expect(screen.queryByText(ownText)).not.toBeInTheDocument();
    });

    it('sends a person whose session Janua refuses to sign in', async () => {
        vi.useFakeTimers();
        storeSession();
        const restore = expectProviderRejection();
        try {
            const answer = heldIdentity();
            open(page, path);
            await act(async () => { await vi.advanceTimersByTimeAsync(500); });
            expect(leftThePage()).toBe(false);
            await act(async () => { answer(json(401, { detail: 'Not authenticated' })); });
            // The SDK retries the refresh for about three seconds before it gives up.
            await act(async () => { await vi.advanceTimersByTimeAsync(5_000); });
            expect(nav.replace).toHaveBeenCalledTimes(1);
            expect(nav.replace).toHaveBeenCalledWith(`/login?redirect=${encodeURIComponent(path)}`);
            expect(screen.queryByText(ownText)).not.toBeInTheDocument();
        } finally {
            await vi.runOnlyPendingTimersAsync();
            restore();
        }
    });

    it('stops waiting when Janua never answers', async () => {
        vi.useFakeTimers();
        storeSession();
        heldIdentity();
        open(page, path);
        await act(async () => { await vi.advanceTimersByTimeAsync(9_000); });
        expect(leftThePage()).toBe(false);
        await act(async () => { await vi.advanceTimersByTimeAsync(2_000); });
        expect(nav.replace).toHaveBeenCalledTimes(1);
        expect(nav.replace).toHaveBeenCalledWith(`/login?redirect=${encodeURIComponent(path)}`);
    });
});
