import { fireEvent, render, screen } from '@testing-library/react';
import { afterEach, expect, it, vi } from 'vitest';

vi.mock('@/components/providers/LanguageContext', () => ({
    useLang: () => ({ lang: 'es', setLang: vi.fn() }),
}));

import JurisprudenciaPage from '@/app/jurisprudencia/page';

afterEach(() => vi.unstubAllGlobals());

it.each([
    ['refuses', async () => new Response('', { status: 429 })],
    ['cannot be reached', async () => { throw new TypeError('fetch failed'); }],
])('says that the search failed when the API %s', async (_, answer) => {
    vi.stubGlobal('fetch', vi.fn(answer));
    const { container } = render(<JurisprudenciaPage />);
    fireEvent.change(container.querySelector('input')!, { target: { value: 'amparo' } });
    fireEvent.submit(container.querySelector('form')!);
    expect(await screen.findByRole('alert')).toHaveTextContent('No se pudo cargar la jurisprudencia. Intenta de nuevo.');
});
