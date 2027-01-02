import { render, screen, within } from '@testing-library/react';
import { describe, expect, it, vi } from 'vitest';
import BusquedaPage from '@/app/busqueda/page';
import { LanguageProvider } from '@/components/providers/LanguageContext';
import { makeSearchResponse } from '../fixtures/mockFactories';
import { defaultAuthState } from '../helpers/auth-mock';

const { search } = vi.hoisted(() => ({ search: vi.fn() }));

vi.mock('@/components/providers/AuthContext', () => ({ useAuth: () => defaultAuthState }));
vi.mock('next/navigation', () => ({
    useSearchParams: () => new URLSearchParams('q=industria electrica'),
    useRouter: () => ({ push: vi.fn(), replace: vi.fn() }),
    usePathname: () => '/busqueda',
}));
vi.mock('@/lib/api', async (original) => ({
    ...(await original<object>()),
    api: {
        search,
        suggest: vi.fn(async () => []),
        getStates: vi.fn(async () => ({ states: [] })),
        getMunicipalities: vi.fn(async () => []),
    },
}));

describe('search results of repealed laws', () => {
    it('marks the repealed law and no other', async () => {
        const data = makeSearchResponse(3);
        const statuses = ['vigente', 'abrogada', 'unknown'];
        search.mockResolvedValue({
            ...data,
            results: data.results.map((result, i) => ({ ...result, status: statuses[i] })),
        });

        render(
            <LanguageProvider>
                <BusquedaPage />
            </LanguageProvider>,
        );

        const card = (await screen.findByText('Ley de Prueba 2')).closest('a')!;
        expect(within(card).getByText('Abrogada')).toBeInTheDocument();
        for (const name of ['Ley de Prueba 1', 'Ley de Prueba 3']) {
            const other = screen.getByText(name).closest('a')!;
            expect(within(other).queryByText('Abrogada')).toBeNull();
        }
    });
});
