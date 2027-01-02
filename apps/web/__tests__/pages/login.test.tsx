import { render, screen, fireEvent } from '@testing-library/react';
import { describe, it, expect, vi, beforeEach } from 'vitest';
import { defaultAuthState, mockAuth } from '../helpers/auth-mock';
import { makeLangMock, langState } from '../helpers/lang-mock';

// Mock next/navigation
const mockReplace = vi.fn();
let mockSearchParams = new URLSearchParams();
vi.mock('next/navigation', () => ({
    useRouter: () => ({ replace: mockReplace }),
    useSearchParams: () => mockSearchParams,
}));

// The sign-up form needs the real SDK; signing in does not use it.
vi.mock('@janua/nextjs', () => ({
    JanuaProvider: ({ children }: { children: React.ReactNode }) => <>{children}</>,
    SignUp: ({ onSuccess }: { onSuccess: () => void }) => (
        <button data-testid="sign-up" onClick={onSuccess}>form</button>
    ),
}));

// Mock LanguageContext
const mockUseLang = makeLangMock();
vi.mock('@/components/providers/LanguageContext', () => ({
    useLang: () => mockUseLang(),
}));

// Mock AuthContext
const mockUseAuth = vi.fn(() => defaultAuthState);
vi.mock('@/components/providers/AuthContext', () => ({
    useAuth: () => mockUseAuth(),
}));

// Mock PostHog
const mockTrackEvent = vi.fn();
vi.mock('@/lib/analytics/posthog', () => ({
    trackEvent: (...args: any[]) => mockTrackEvent(...args),
}));

import LoginPage from '@/app/login/page';

describe('LoginPage', () => {
    beforeEach(() => {
        vi.clearAllMocks();
        mockSearchParams = new URLSearchParams();
        mockUseLang.mockReturnValue(langState('es'));
        mockUseAuth.mockReturnValue(defaultAuthState);
    });

    it('signs in on Janua, with the way back', () => {
        mockSearchParams = new URLSearchParams({ redirect: '/cuenta/billing' });
        render(<LoginPage />);
        expect(screen.getByRole('heading')).toHaveTextContent('Iniciar sesión');
        expect(screen.getByRole('link', { name: 'Iniciar sesión' })).toHaveAttribute(
            'href',
            '/api/auth/sso?redirect=%2Fcuenta%2Fbilling&lang=es',
        );
        expect(screen.queryByRole('alert')).not.toBeInTheDocument();
    });

    it('says when a sign-in failed', () => {
        mockSearchParams = new URLSearchParams({ error: '1' });
        render(<LoginPage />);
        expect(screen.getByRole('alert')).toHaveTextContent('No se pudo iniciar sesión');
    });

    it('sends a person who made an account to sign in, and keeps none of the form\'s tokens', () => {
        const assign = vi.fn();
        vi.stubGlobal('location', { ...window.location, assign });
        localStorage.setItem('janua_access_token', 'synthetic');
        render(<LoginPage />);
        fireEvent.click(screen.getByText('¿No tienes cuenta? Regístrate'));
        expect(screen.getByRole('heading')).toHaveTextContent('Crear cuenta');
        fireEvent.click(screen.getByTestId('sign-up'));
        expect(assign).toHaveBeenCalledWith('/api/auth/sso?redirect=%2Fcuenta&lang=es');
        expect(localStorage.getItem('janua_access_token')).toBeNull();
        vi.unstubAllGlobals();
    });

    it('redirects when already authenticated', () => {
        mockUseAuth.mockReturnValue(mockAuth({ isAuthenticated: true }));
        render(<LoginPage />);
        expect(mockReplace).toHaveBeenCalledWith('/cuenta');
    });

    it.each([
        ['/cuenta/billing', '/cuenta/billing'],
        ['https://example.test/cuenta', '/cuenta'],
        ['//example.test', '/cuenta'],
    ])('returns to a page on this site only: %s', (redirect, expected) => {
        mockSearchParams = new URLSearchParams({ redirect });
        mockUseAuth.mockReturnValue(mockAuth({ isAuthenticated: true }));
        render(<LoginPage />);
        expect(mockReplace).toHaveBeenCalledWith(expected);
    });

    it('renders English content', () => {
        mockUseLang.mockReturnValue(langState('en'));
        render(<LoginPage />);
        expect(screen.getByRole('link', { name: 'Sign in' }).getAttribute('href')).toContain('lang=en');
    });

    it('renders Nahuatl content', () => {
        mockUseLang.mockReturnValue(langState('nah'));
        render(<LoginPage />);
        expect(screen.getByRole('link', { name: 'Xicalaqui' })).toBeDefined();
    });

    it('tracks login page viewed event', () => {
        render(<LoginPage />);
        expect(mockTrackEvent).toHaveBeenCalledWith('auth.login_page_viewed', { mode: 'signin' });
    });

    it('tracks auth.mode_switched when toggling to signup', () => {
        render(<LoginPage />);
        fireEvent.click(screen.getByText('\u00bfNo tienes cuenta? Reg\u00edstrate'));
        expect(mockTrackEvent).toHaveBeenCalledWith('auth.mode_switched', {
            from: 'signin',
            to: 'signup',
        });
    });
});
