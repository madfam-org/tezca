import { act, fireEvent, render, screen, waitFor } from '@testing-library/react';
import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest';
import { LanguageSync } from '@/components/LanguageSync';
import { LanguageToggle } from '@/components/LanguageToggle';
import { LanguageProvider, useLang } from '@/components/providers/LanguageContext';

const router = vi.hoisted(() => ({ refresh: vi.fn(), replace: vi.fn() }));
vi.mock('next/navigation', () => ({ useRouter: () => router }));

function Shown() {
    return <p data-testid="lang">{useLang().lang}</p>;
}

async function open(address: string) {
    window.history.replaceState(null, '', address);
    await act(async () => {
        render(<LanguageProvider><LanguageSync /><LanguageToggle /><Shown /></LanguageProvider>);
    });
}

const shown = () => screen.getByTestId('lang').textContent;
const forget = () => { document.cookie = 'preferred-lang=; path=/; max-age=0'; localStorage.clear(); };

beforeEach(() => { forget(); router.refresh.mockClear(); router.replace.mockClear(); });
afterEach(forget);

describe('LanguageSync', () => {
    it('leaves a first visit alone: no cookie and no second request', async () => {
        await open('/terminos');
        expect(shown()).toBe('es');
        expect(document.cookie).toBe('');
        expect(router.refresh).not.toHaveBeenCalled();
    });

    it('asks for the page again, once, when a reader chooses English', async () => {
        await open('/terminos');
        fireEvent.click(screen.getByText('EN'));
        await waitFor(() => expect(router.refresh).toHaveBeenCalledTimes(1));
        expect(document.cookie).toContain('preferred-lang=en');
    });

    it('goes back to Spanish', async () => {
        document.cookie = 'preferred-lang=en; path=/';
        localStorage.setItem('preferred-lang', 'en');
        await open('/terminos');
        expect(router.refresh).not.toHaveBeenCalled();
        fireEvent.click(screen.getByText('ES'));
        await waitFor(() => expect(router.refresh).toHaveBeenCalledTimes(1));
        expect(document.cookie).toContain('preferred-lang=es');
    });

    it('tells the server of a choice made before the cookie existed', async () => {
        localStorage.setItem('preferred-lang', 'en');
        await open('/terminos');
        expect(document.cookie).toContain('preferred-lang=en');
        expect(router.refresh).toHaveBeenCalledTimes(1);
    });

    it('makes the address speak for the menu too, without asking again', async () => {
        await open('/terminos?lang=en');
        expect(shown()).toBe('en');
        expect(document.cookie).toContain('preferred-lang=en');
        expect(router.refresh).not.toHaveBeenCalled();
        expect(router.replace).not.toHaveBeenCalled();
    });

    it('changes the language in the address, and keeps the rest of it', async () => {
        await open('/categorias/civil?page=2&lang=en#lista');
        fireEvent.click(screen.getByText('NAH'));
        await waitFor(() =>
            expect(router.replace).toHaveBeenCalledWith('/categorias/civil?page=2&lang=nah#lista', { scroll: false }));
        expect(router.refresh).not.toHaveBeenCalled();
    });
});
