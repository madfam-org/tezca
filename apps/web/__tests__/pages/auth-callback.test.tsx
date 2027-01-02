import { act, render, screen } from '@testing-library/react';
import { beforeEach, describe, expect, it, vi } from 'vitest';

const nav = vi.hoisted(() => ({ replace: vi.fn(), query: '' }));
const router = vi.hoisted(() => ({ replace: (to: string) => nav.replace(to) }));
vi.mock('next/navigation', () => ({
    useRouter: () => router,
    useSearchParams: () => new URLSearchParams(nav.query),
}));
const renewSession = vi.hoisted(() => vi.fn());
vi.mock('@/lib/session', () => ({ renewSession }));

import AuthCallbackPage from '@/app/auth/callback/page';

describe('the last step of signing in', () => {
    beforeEach(() => {
        nav.replace.mockReset();
        nav.query = 'next=%2Fcuenta%2Fbilling';
    });

    it('goes on to where the person was going', async () => {
        renewSession.mockResolvedValue(true);
        render(<AuthCallbackPage />);
        expect(screen.getByRole('status')).toHaveTextContent('Completando inicio de sesión');
        await act(async () => {});
        expect(nav.replace).toHaveBeenCalledExactlyOnceWith('/cuenta/billing');
    });

    it('goes back to the sign-in page when there is no session', async () => {
        renewSession.mockResolvedValue(false);
        render(<AuthCallbackPage />);
        await act(async () => {});
        expect(nav.replace).toHaveBeenCalledExactlyOnceWith('/login?redirect=%2Fcuenta%2Fbilling&error=1');
    });
});
