import { act, render, screen, waitFor } from '@testing-library/react';
import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest';

const nav = vi.hoisted(() => ({ replace: vi.fn(), path: '/cuenta/billing' }));
vi.mock('next/navigation', () => ({
    useRouter: () => ({ replace: nav.replace, push: vi.fn() }),
    usePathname: () => nav.path,
    useSearchParams: () => new URLSearchParams(),
}));
vi.mock('@/lib/config', () => ({ MONETIZATION_ENABLED: true, API_BASE_URL: 'https://api.example.test' }));
vi.mock('@/components/providers/LanguageContext', () => ({
    useLang: () => ({ lang: 'es' as const, setLang: vi.fn() }),
}));
vi.mock('@/lib/analytics/posthog', () => ({
    trackEvent: vi.fn(),
    identifyUser: vi.fn(),
    resetUser: vi.fn(),
}));

import { AuthProvider } from '@/components/providers/AuthContext';
import { renewSession } from '@/lib/session';
import CuentaLayout from '@/app/cuenta/layout';
import BillingPage from '@/app/cuenta/billing/page';
import CuentaPage from '@/app/cuenta/page';

const jwt = (claims: object) => `h.${btoa(JSON.stringify(claims))}.s`;
const inAnHour = () => Math.floor(Date.now() / 1000) + 3600;
const PERSON = { sub: 'person-1', email: 'person@example.test', tezca_tier: 'essentials' };

const json = (status: number, body: unknown) =>
    new Response(JSON.stringify(body), { status, headers: { 'content-type': 'application/json' } });

/** Answers the renewal only when the test says so, like a real network. */
let answer!: (r: Response) => void;
function heldRenewal() {
    const held = new Promise<Response>((resolve) => { answer = resolve; });
    vi.stubGlobal('fetch', vi.fn((input: RequestInfo | URL, init?: RequestInit) => {
        if (String(input) !== '/api/auth/token') return Promise.resolve(json(404, {}));
        return Promise.race([
            held.then((r) => r.clone()),
            new Promise<never>((_, reject) => {
                init?.signal?.addEventListener('abort', () => reject(new Error('aborted')));
            }),
        ]);
    }));
}

function open(page: React.ReactElement, path: string) {
    nav.path = path;
    window.history.replaceState({}, '', path);
    return render(<AuthProvider><CuentaLayout>{page}</CuentaLayout></AuthProvider>);
}

/** A person who signed in earlier and whose access token has expired. */
function storeExpiredSession() {
    localStorage.setItem('janua_token', jwt({ ...PERSON, exp: 1 }));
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

    afterEach(async () => {
        // The session belongs to the browser page: leave none for the next test.
        await act(async () => {
            answer(json(401, {}));
            await renewSession();
            await renewSession();
        });
        vi.unstubAllGlobals();
        vi.restoreAllMocks();
    });

    it('opens at once for a person with a session', async () => {
        heldRenewal();
        localStorage.setItem('janua_token', jwt({ ...PERSON, exp: inAnHour() }));
        open(page, path);
        await waitFor(() => expect(screen.getAllByText(ownText).length).toBeGreaterThan(0));
        expect(leftThePage()).toBe(false);
    });

    it('keeps a signed-in person there while the session is renewed, and after', async () => {
        storeExpiredSession();
        heldRenewal();
        open(page, path);
        await act(async () => { await new Promise((r) => setTimeout(r, 50)); });
        expect(screen.getByRole('status')).toHaveTextContent('Verificando tu sesión');
        expect(leftThePage()).toBe(false);

        await act(async () => { answer(json(200, { access_token: jwt({ ...PERSON, exp: inAnHour() }) })); });
        await waitFor(() => expect(screen.getAllByText(ownText).length).toBeGreaterThan(0));
        expect(leftThePage()).toBe(false);
    });

    it('sends a person with no session to sign in at once, with the way back', async () => {
        heldRenewal(); // no answer, and none is needed
        open(page, `${path}?plan=essentials`);
        await waitFor(() =>
            expect(nav.replace).toHaveBeenCalledWith(
                `/login?redirect=${encodeURIComponent(`${path}?plan=essentials`)}`,
            ),
        );
        expect(nav.replace).toHaveBeenCalledTimes(1);
        expect(screen.queryByText(ownText)).not.toBeInTheDocument();
    });

    it('sends a person whose session was refused to sign in', async () => {
        storeExpiredSession();
        heldRenewal();
        open(page, path);
        await act(async () => { await new Promise((r) => setTimeout(r, 50)); });
        expect(leftThePage()).toBe(false);
        await act(async () => { answer(json(401, { error: 'signed_out' })); });
        await waitFor(() => expect(nav.replace).toHaveBeenCalledWith(`/login?redirect=${encodeURIComponent(path)}`));
        expect(nav.replace).toHaveBeenCalledTimes(1);
        expect(screen.queryByText(ownText)).not.toBeInTheDocument();
    });

    it('stops waiting when nobody answers', async () => {
        const noAnswer = new AbortController();
        vi.spyOn(AbortSignal, 'timeout').mockReturnValue(noAnswer.signal);
        storeExpiredSession();
        heldRenewal();
        open(page, path);
        await act(async () => { await new Promise((r) => setTimeout(r, 50)); });
        expect(leftThePage()).toBe(false);
        expect(AbortSignal.timeout).toHaveBeenCalledWith(10_000);
        await act(async () => { noAnswer.abort(); });
        await waitFor(() => expect(nav.replace).toHaveBeenCalledWith(`/login?redirect=${encodeURIComponent(path)}`));
    });
});
