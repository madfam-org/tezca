import { render, screen, fireEvent } from '@testing-library/react';
import { describe, it, expect, vi, beforeEach } from 'vitest';
import { defaultAuthState, mockAuth } from '../helpers/auth-mock';

// Mock next/navigation
vi.mock('next/navigation', () => ({
    usePathname: vi.fn(() => '/busqueda'),
    useRouter: vi.fn(() => ({ push: vi.fn() })),
    useSearchParams: vi.fn(() => new URLSearchParams()),
}));

// Mock next-themes
vi.mock('next-themes', () => ({
    useTheme: vi.fn(() => ({ theme: 'light', setTheme: vi.fn() })),
}));

// Mock LanguageContext
vi.mock('@/components/providers/LanguageContext', () => ({
    useLang: vi.fn(() => ({ lang: 'es', setLang: vi.fn() })),
    LanguageProvider: ({ children }: { children: React.ReactNode }) => <>{children}</>,
}));

// Mock AuthContext
vi.mock('@/components/providers/AuthContext', () => ({
    useAuth: vi.fn(() => defaultAuthState),
}));

// Mock CommandSearch
vi.mock('@/components/CommandSearch', () => ({
    CommandSearchTrigger: () => <button data-testid="command-search-trigger" aria-label="Buscar leyes y artículos...">Search</button>,
}));

import { Navbar } from '@/components/Navbar';
import { useAuth } from '@/components/providers/AuthContext';

describe('Navbar', () => {
    beforeEach(() => {
        vi.clearAllMocks();
        vi.mocked(useAuth).mockReturnValue(defaultAuthState);
    });

    it('renders brand name', () => {
        render(<Navbar />);
        expect(screen.getByText('Tezca')).toBeDefined();
    });

    it('renders nav links', () => {
        render(<Navbar />);
        expect(screen.getByText('Inicio')).toBeDefined();
        expect(screen.getByText('Buscar')).toBeDefined();
        expect(screen.getByText('Explorar')).toBeDefined();
        expect(screen.getByText('Favoritos')).toBeDefined();
    });

    it('has mobile menu button', () => {
        render(<Navbar />);
        const btn = screen.getByLabelText('Abrir menú');
        expect(btn).toBeDefined();
    });

    it('toggles mobile menu', () => {
        render(<Navbar />);
        const btn = screen.getByLabelText('Abrir menú');
        fireEvent.click(btn);
        expect(screen.getByLabelText('Cerrar menú')).toBeDefined();
    });

    it('highlights active link', () => {
        render(<Navbar />);
        // /search is the mocked pathname
        const searchLinks = screen.getAllByText('Buscar');
        const desktopLink = searchLinks[0];
        expect(desktopLink.className).toContain('text-primary');
    });

    it('renders command search trigger', () => {
        render(<Navbar />);
        expect(screen.getByTestId('command-search-trigger')).toBeDefined();
    });

    it('shows sign-in button when unauthenticated', () => {
        render(<Navbar />);
        expect(screen.getByLabelText('Iniciar sesión')).toBeInTheDocument();
    });

    it('the sign-in link brings the person back to the page they were on', () => {
        render(<Navbar />);
        expect(screen.getByLabelText('Iniciar sesión')).toHaveAttribute('href', '/login?redirect=%2Fbusqueda');
    });

    it('shows the way to the account when signed in, on a phone too', () => {
        vi.mocked(useAuth).mockReturnValue(mockAuth({
            isAuthenticated: true,
            tier: 'essentials',
            userId: 'test-user',
            email: 'test@example.com',
            name: 'Test User',
        }));
        render(<Navbar />);
        expect(screen.queryByLabelText('Iniciar sesión')).not.toBeInTheDocument();
        const account = screen.getByLabelText('Mi cuenta');
        expect(account).toHaveAttribute('href', '/cuenta');
        expect(account.className.split(' ')).not.toContain('hidden');
    });
});
