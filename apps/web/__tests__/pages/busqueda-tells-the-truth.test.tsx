import { act, fireEvent, render, screen, waitFor } from '@testing-library/react';
import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest';
import BusquedaPage from '@/app/busqueda/page';
import { LanguageProvider } from '@/components/providers/LanguageContext';
import { APIError } from '@/lib/api';
import { makeSearchResponse } from '../fixtures/mockFactories';
import { defaultAuthState } from '../helpers/auth-mock';

const { search, suggest, getStates } = vi.hoisted(() => ({
    search: vi.fn(),
    suggest: vi.fn(async () => []),
    getStates: vi.fn(async () => ({ states: ['Jalisco'] })),
}));

vi.mock('@/components/providers/AuthContext', () => ({ useAuth: () => defaultAuthState }));
vi.mock('next/navigation', async () => {
    const { useAddressParams } = await import('../helpers/address-mock');
    return {
        useSearchParams: useAddressParams,
        useRouter: () => ({ push: vi.fn(), replace: vi.fn() }),
        usePathname: () => '/busqueda',
    };
});
vi.mock('@/lib/api', async (original) => ({
    ...(await original<object>()),
    api: { search, suggest, getStates, getMunicipalities: vi.fn(async () => []) },
}));

const NOTHING_FOUND = /No se encontraron resultados/;
const NOT_SEARCHED = /Tezca no hizo esta búsqueda/;

function open(address: string) {
    window.history.replaceState(null, '', address);
    return render(
        <LanguageProvider>
            <BusquedaPage />
        </LanguageProvider>,
    );
}

/** The button of a level of government. By its text: a search by role is slow on a page this size. */
function level(name: string) {
    return screen.getByText(name, { selector: 'button' });
}

function answer(overrides: object = {}) {
    return { ...makeSearchResponse(3, { total: 30 }), ...overrides };
}

beforeEach(() => {
    search.mockReset().mockResolvedValue(answer());
    suggest.mockClear();
    getStates.mockClear();
});

describe('a search that was not made', () => {
    afterEach(() => {
        vi.useRealTimers();
    });

    it('says that the limit was reached, never that nothing was found', async () => {
        search.mockRejectedValue(new APIError(429, 'rate_limited', 42));
        open('/busqueda?q=aguinaldo');

        expect(await screen.findByText(NOT_SEARCHED)).toBeInTheDocument();
        expect(screen.getByText('Podrás buscar de nuevo en 42 segundos.')).toBeInTheDocument();
        expect(screen.queryByText(NOTHING_FOUND)).toBeNull();
        expect(screen.queryByText(/^0 resultados/)).toBeNull();
    });

    it('takes away the earlier results, which answer another question', async () => {
        open('/busqueda?q=aguinaldo');
        await screen.findByText('Ley de Prueba 1');

        search.mockRejectedValue(new APIError(429, 'rate_limited', 42));
        fireEvent.click(level('Estatal'));

        await screen.findByText(NOT_SEARCHED);
        expect(screen.queryByText('Ley de Prueba 1')).toBeNull();
    });

    it('offers the same search again when the wait ends', async () => {
        vi.useFakeTimers({ shouldAdvanceTime: true });
        search.mockRejectedValueOnce(new APIError(429, 'rate_limited', 2));
        open('/busqueda?q=aguinaldo');

        const notice = (await screen.findByText(NOT_SEARCHED)).parentElement!;
        const again = notice.querySelector('button')!;
        expect(again).toBeDisabled();
        await act(() => vi.advanceTimersByTimeAsync(3_000));
        expect(again).toBeEnabled();
        expect(screen.queryByText(/Podrás buscar/)).toBeNull();

        fireEvent.click(again);
        expect(await screen.findByText('Ley de Prueba 1')).toBeInTheDocument();
    });

    it('does not say that nothing was found when the search fails', async () => {
        search.mockRejectedValue(new APIError(500, 'broken'));
        open('/busqueda?q=aguinaldo');

        expect(await screen.findByText('Error al buscar')).toBeInTheDocument();
        expect(screen.queryByText(NOTHING_FOUND)).toBeNull();
    });

    it('still says so when a search was made and found nothing', async () => {
        search.mockResolvedValue({ results: [], total: 0, facets: {} });
        open('/busqueda?q=aguinaldo');

        expect(await screen.findByText(NOTHING_FOUND)).toBeInTheDocument();
    });
});

describe('one search for each question', () => {
    it('opens with one request, and no list of suggestions over the results', async () => {
        open('/busqueda?q=aguinaldo');
        await screen.findByText('Ley de Prueba 1');
        await new Promise((resolve) => setTimeout(resolve, 400));

        expect(search).toHaveBeenCalledTimes(1);
        expect(suggest).not.toHaveBeenCalled();
        expect(getStates).not.toHaveBeenCalled();
    });

    it('searches once what is typed in the box when «Buscar» is pressed', async () => {
        open('/busqueda?q=aguinaldo');
        await screen.findByText('Ley de Prueba 1');

        fireEvent.change(screen.getByPlaceholderText(/^Buscar por artículo/), { target: { value: 'amparo' } });
        fireEvent.click(screen.getByText('Buscar'));

        await waitFor(() => expect(search).toHaveBeenCalledTimes(2));
        expect(search.mock.lastCall![0]).toBe('amparo');
        expect(window.location.search).toContain('q=amparo');
        await screen.findByText('Ley de Prueba 1');
        expect(search).toHaveBeenCalledTimes(2);
    });

    it('suggests laws for what is being typed, not for the words already searched', async () => {
        open('/busqueda?q=aguinaldo');
        await screen.findByText('Ley de Prueba 1');

        fireEvent.change(screen.getByPlaceholderText(/^Buscar por artículo/), { target: { value: 'amparo' } });

        await waitFor(() => expect(suggest).toHaveBeenCalled());
        expect(suggest.mock.calls).toEqual([['amparo']]);
    });

    it('goes back to the search before', async () => {
        open('/busqueda?q=aguinaldo&jurisdiction=federal');
        await screen.findByText('Ley de Prueba 1');
        fireEvent.click(level('Estatal'));
        await waitFor(() => expect(search).toHaveBeenCalledTimes(2));
        expect(search.mock.lastCall![1].jurisdiction).toEqual(['federal', 'state']);

        act(() => window.history.back());

        await waitFor(() => expect(search).toHaveBeenCalledTimes(3));
        expect(search.mock.lastCall![1].jurisdiction).toEqual(['federal']);
    });

    it('can leave every level unchosen', async () => {
        open('/busqueda?q=aguinaldo&jurisdiction=federal');
        await screen.findByText('Ley de Prueba 1');
        fireEvent.click(level('Federal'));

        await waitFor(() => expect(search).toHaveBeenCalledTimes(2));
        expect(search.mock.lastCall![1].jurisdiction).toEqual([]);
        expect(level('Federal')).toHaveAttribute('aria-pressed', 'false');
    });

    it('shows the last page when the address asks for one that is too far', async () => {
        search
            .mockResolvedValueOnce({ results: [], total: 30, total_pages: 3, facets: {} })
            .mockResolvedValueOnce(answer());
        open('/busqueda?q=aguinaldo&page=9');

        expect(await screen.findByText('Ley de Prueba 1')).toBeInTheDocument();
        expect(search.mock.lastCall![1].page).toBe(3);
        expect(screen.queryByText(NOTHING_FOUND)).toBeNull();
    });
});
