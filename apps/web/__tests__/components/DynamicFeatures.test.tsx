import { render, screen, waitFor } from '@testing-library/react';
import { describe, it, expect, vi, beforeEach } from 'vitest';

// Mock LanguageContext
vi.mock('@/components/providers/LanguageContext', () => ({
    useLang: vi.fn(() => ({ lang: 'es', setLang: vi.fn() })),
    LOCALE_MAP: { es: 'es-MX', en: 'en-US', nah: 'es-MX' },
}));

const mockGetStats = vi.fn();

vi.mock('@/lib/api', () => ({
    api: {
        getStats: (...args: any[]) => mockGetStats(...args),
    },
}));

import { DynamicFeatures } from '@/components/DynamicFeatures';
import { useLang } from '@/components/providers/LanguageContext';

const MOCK_STATS = {
    total_laws: 35000,
    federal_count: 2000,
    state_count: 30000,
    municipal_count: 3000,
    legislative_count: 20000,
    non_legislative_count: 15000,
    total_articles: 1071445,
    with_text: { federal: 1900, state: 28500, municipal: 2950 },
    federal_coverage: 90,
    state_coverage: 85,
    municipal_coverage: 30,
    total_coverage: 75,
    last_update: '2026-03-01',
    recent_laws: [],
    coverage: {
        leyes_vigentes: { count: 35000, universe: 45000, percentage: 78 },
        federal: { count: 2000, universe: 2500, percentage: 80 },
        state: { count: 30000, universe: 35000, percentage: 86 },
        municipal: { count: 3000, universe: null, percentage: null },
    },
};

describe('DynamicFeatures', () => {
    beforeEach(() => {
        vi.clearAllMocks();
        (useLang as ReturnType<typeof vi.fn>).mockReturnValue({ lang: 'es', setLang: vi.fn() });
    });

    // ---------------------------------------------------------------
    // 1. Shows loading skeletons
    // ---------------------------------------------------------------
    it('shows loading skeletons while fetching', () => {
        mockGetStats.mockReturnValue(new Promise(() => {}));
        render(<DynamicFeatures />);

        const pulses = document.querySelectorAll('.animate-pulse');
        expect(pulses.length).toBeGreaterThanOrEqual(1);
    });

    // ---------------------------------------------------------------
    // 2. Says how many laws have text, and no percentage
    // ---------------------------------------------------------------
    it('says how many laws have text, by level', async () => {
        mockGetStats.mockResolvedValue(MOCK_STATS);
        render(<DynamicFeatures />);

        expect(await screen.findByText('Leyes con texto')).toBeInTheDocument();
        expect(screen.getByText('Federales: 1,900. Estatales: 28,500. Municipales: 2,950.')).toBeInTheDocument();
        expect(document.body).not.toHaveTextContent('%');
    });

    // ---------------------------------------------------------------
    // 3. Renders search feature with article count
    // ---------------------------------------------------------------
    it('renders search feature with article count', async () => {
        mockGetStats.mockResolvedValue(MOCK_STATS);
        render(<DynamicFeatures />);

        await waitFor(() => {
            expect(screen.getByText('Búsqueda Completa')).toBeInTheDocument();
            expect(screen.getByText(/1,071,445.*artículos indexados/)).toBeInTheDocument();
        });
    });

    it('stands without a figure that the API does not send, and states no zero', async () => {
        const { total_articles, coverage, ...rest } = MOCK_STATS;
        expect([total_articles, coverage]).toBeDefined();
        mockGetStats.mockResolvedValue(rest);
        render(<DynamicFeatures />);

        expect(await screen.findByText('Búsqueda Completa')).toBeInTheDocument();
        expect(screen.queryByText(/artículos indexados/)).not.toBeInTheDocument();
    });

    // ---------------------------------------------------------------
    // 4. Renders states feature
    // ---------------------------------------------------------------
    it('renders 32 states feature card', async () => {
        mockGetStats.mockResolvedValue(MOCK_STATS);
        render(<DynamicFeatures />);

        await waitFor(() => {
            expect(screen.getByText('32 Estados Cubiertos')).toBeInTheDocument();
            expect(screen.getByText('Legislación de todas las entidades federativas del país')).toBeInTheDocument();
        });
    });

    // ---------------------------------------------------------------
    // 6. The laws with text could not be counted
    // ---------------------------------------------------------------
    it('says how many laws are on record when those with text could not be counted', async () => {
        mockGetStats.mockResolvedValue({ ...MOCK_STATS, with_text: null });
        render(<DynamicFeatures />);

        expect(await screen.findByText('35,000 leyes registradas')).toBeInTheDocument();
        expect(screen.queryByText('Leyes con texto')).not.toBeInTheDocument();
    });

    // ---------------------------------------------------------------
    // 7. English labels
    // ---------------------------------------------------------------
    it('renders English labels when lang is en', async () => {
        (useLang as ReturnType<typeof vi.fn>).mockReturnValue({ lang: 'en', setLang: vi.fn() });
        mockGetStats.mockResolvedValue(MOCK_STATS);
        render(<DynamicFeatures />);

        await waitFor(() => {
            expect(screen.getByText('Full-Text Search')).toBeInTheDocument();
            expect(screen.getByText('32 States Covered')).toBeInTheDocument();
            expect(screen.getByText('Laws with text')).toBeInTheDocument();
            expect(screen.getByText('Federal: 1,900. State: 28,500. Municipal: 2,950.')).toBeInTheDocument();
        });
    });

    // ---------------------------------------------------------------
    // 8. Nahuatl labels
    // ---------------------------------------------------------------
    it('renders Nahuatl labels when lang is nah', async () => {
        (useLang as ReturnType<typeof vi.fn>).mockReturnValue({ lang: 'nah', setLang: vi.fn() });
        mockGetStats.mockResolvedValue(MOCK_STATS);
        render(<DynamicFeatures />);

        await waitFor(() => {
            expect(screen.getByText('32 Altepetl')).toBeInTheDocument();
            expect(screen.getByText('Mochi Tlahcuilōlli Tlatemoliztli')).toBeInTheDocument();
        });
        // Until a speaker checks them, the new words are the Spanish ones, and marked so.
        expect(screen.getByText('Leyes con texto').closest('[lang]')).toHaveAttribute('lang', 'es');
    });

    // ---------------------------------------------------------------
    // 9. Handles API failure gracefully
    // ---------------------------------------------------------------
    it('handles API failure gracefully without crashing', async () => {
        mockGetStats.mockRejectedValue(new Error('API error'));
        render(<DynamicFeatures />);

        expect(await screen.findByText('Búsqueda Completa')).toBeInTheDocument();
        expect(screen.queryByText(/leyes registradas|Leyes con texto/)).not.toBeInTheDocument();
        // A figure that could not be read is not a zero
        expect(screen.queryByText(/^0 /)).toBeNull();
    });

    // ---------------------------------------------------------------
    // 10. Three feature cards rendered
    // ---------------------------------------------------------------
    it('renders exactly 3 feature cards', async () => {
        mockGetStats.mockResolvedValue(MOCK_STATS);
        render(<DynamicFeatures />);

        await waitFor(() => {
            const headings = document.querySelectorAll('h3');
            expect(headings.length).toBe(3);
        });
    });

    // ---------------------------------------------------------------
    // 13. Feature icons present
    // ---------------------------------------------------------------
    it('renders feature icons', async () => {
        mockGetStats.mockResolvedValue(MOCK_STATS);
        render(<DynamicFeatures />);

        await waitFor(() => {
            // Icons are emoji strings rendered in the Feature component
            const container = document.querySelector('.grid');
            expect(container?.textContent).toContain('✨');
            expect(container?.textContent).toContain('🔍');
        });
    });
});
