import { render, screen } from '@testing-library/react';
import { describe, it, expect, vi } from 'vitest';
import { defaultAuthState } from '../../helpers/auth-mock';
import { useMexicoTime } from '../../helpers/mexico-time';

vi.mock('@/components/providers/AuthContext', () => ({
    useAuth: vi.fn(() => defaultAuthState),
}));

import { LawHeader } from '@/components/laws/LawHeader';
import { LanguageProvider } from '@/components/providers/LanguageContext';
import { BookmarksProvider } from '@/components/providers/BookmarksContext';

function renderWithProviders(ui: React.ReactElement) {
    return render(
        <LanguageProvider>
            <BookmarksProvider>{ui}</BookmarksProvider>
        </LanguageProvider>
    );
}

describe('LawHeader', () => {
    useMexicoTime();

    const mockLaw = {
        official_id: 'test_law',
        name: 'Ley de Prueba',
        category: 'ley',
        tier: 'federal',
        state: null,
    };

    const mockVersion = {
        publication_date: '2024-01-01',
        dof_url: 'https://example.com',
    };

    it('renders law name correctly', () => {
        renderWithProviders(<LawHeader law={mockLaw} version={mockVersion} />);
        expect(screen.getByText('Ley de Prueba')).toBeInTheDocument();
    });

    it('renders badges correctly', () => {
        renderWithProviders(<LawHeader law={mockLaw} version={mockVersion} />);
        expect(screen.getByText('Federal')).toBeInTheDocument();
        expect(screen.getByText('ley')).toBeInTheDocument();
    });

    it('renders publication date when provided', () => {
        renderWithProviders(<LawHeader law={mockLaw} version={mockVersion} />);
        expect(screen.getByText('Publicado: 1 de enero de 2024')).toBeInTheDocument();
    });

    it('says the date is that of the last reform when it is', () => {
        const version = {
            ...mockVersion,
            publication_date: '2024-04-01',
            change_summary: 'Texto consolidado. Última reforma DOF 01-04-2024.',
        };
        renderWithProviders(<LawHeader law={mockLaw} version={version} />);
        expect(screen.getByText('Última reforma: 1 de abril de 2024')).toBeInTheDocument();
        expect(screen.queryByText(/Publicado:/)).not.toBeInTheDocument();
    });

    it('shows no date line without a date', () => {
        renderWithProviders(<LawHeader law={mockLaw} version={{ ...mockVersion, publication_date: null }} />);
        expect(screen.queryByText(/Publicado:|Última reforma:/)).not.toBeInTheDocument();
    });

    it('states that a repealed law is repealed', () => {
        renderWithProviders(<LawHeader law={{ ...mockLaw, status: 'abrogada' }} version={mockVersion} />);
        expect(screen.getByText('Esta ley está abrogada')).toBeInTheDocument();
    });

    it.each(['vigente', 'unknown', undefined])('has no repealed notice when the status is %s', (status) => {
        renderWithProviders(<LawHeader law={{ ...mockLaw, status }} version={mockVersion} />);
        expect(screen.queryByText(/abrogada|derogada/)).not.toBeInTheDocument();
    });

    it('renders DOF link when provided', () => {
        renderWithProviders(<LawHeader law={mockLaw} version={mockVersion} />);
        const link = screen.getByText(/Ver documento original|View original document/).closest('a');
        expect(link).toHaveAttribute('href', 'https://example.com');
    });
});
