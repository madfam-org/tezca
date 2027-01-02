import { render, screen } from '@testing-library/react';
import { expect, it, vi } from 'vitest';

vi.mock('next/navigation', () => ({
    useParams: () => ({ state: 'nuevo_leon' }),
    useSearchParams: () => new URLSearchParams(),
}));
vi.mock('@/components/providers/LanguageContext', () => ({ useLang: () => ({ lang: 'es' }) }));

const getLaws = vi.hoisted(() => vi.fn());
vi.mock('@/lib/api', () => ({ api: { getLaws } }));

import StateLawsPage from '@/app/estados/[state]/page';

// The API answered no law at all for «nuevo_leon», the address in the sitemap.
it('asks the API for a state by its name', async () => {
    getLaws.mockResolvedValue({ count: 0, results: [] });
    render(<StateLawsPage />);
    await screen.findByText(/No se encontraron leyes para este estado/);
    expect(getLaws).toHaveBeenCalledWith(expect.objectContaining({ state: 'Nuevo León' }));
});
