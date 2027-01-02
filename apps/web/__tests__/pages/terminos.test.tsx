import { createHash } from 'crypto';
import { render, screen, within } from '@testing-library/react';
import { describe, expect, it, vi } from 'vitest';
import { PAID_PLANS } from '@/app/terminos/paid-plans';

vi.mock('@/components/LanguageToggle', () => ({ LanguageToggle: () => null }));

import TerminosPage from '@/app/terminos/page';

async function open(lang: string) {
    render(await TerminosPage({ searchParams: Promise.resolve({ lang }) }));
    return screen.getAllByRole('heading', { level: 2 }).map((h) => h.textContent ?? '');
}

describe('the terms', () => {
    it.each([
        ['es', '10. Planes de pago', '11. Modificaciones y Contacto'],
        ['en', '10. Paid plans', '11. Modifications and Contact'],
        ['nah', '10. Planes de pago', '11. Tlapatiliztli ihuan Tlanōnōtzaliztli'],
    ])('in %s have the section on paid plans, and count their sections in order', async (lang, tenth, last) => {
        const titles = await open(lang);
        expect(titles.map((title) => parseInt(title, 10))).toEqual([1, 2, 3, 4, 5, 6, 7, 8, 9, 10, 11]);
        expect(titles.slice(-2)).toEqual([tenth, last]);

        const section = screen.getByRole('heading', { name: tenth }).closest('section')!;
        expect(section.querySelectorAll('p')).toHaveLength(8);
        expect(section.getAttribute('lang')).toBe(lang === 'nah' ? 'es' : null);
    });

    it('lead to the prices, to the page to cancel, and to a person', async () => {
        await open('es');
        const section = screen.getByRole('heading', { name: '10. Planes de pago' }).closest('section')!;
        expect(within(section).getAllByRole('link').map((a) => [a.textContent, a.getAttribute('href')])).toEqual([
            ['tezca.mx/precios', '/precios'],
            ['app.dhan.am/billing', 'https://app.dhan.am/billing'],
            ['support@madfam.io', 'mailto:support@madfam.io'],
        ]);
    });
});

describe('the words on paid plans', () => {
    // Change these only together with new words the owner approved.
    it.each([
        ['es', '28b61e66e671cc61'],
        ['en', '1da28e64cc00c813'],
    ] as const)('are the approved ones in %s', (lang, hash) => {
        const text = [PAID_PLANS[lang].title, ...PAID_PLANS[lang].body].join('\n');
        expect(createHash('sha256').update(text).digest('hex').slice(0, 16)).toBe(hash);
    });

    it('name no amount of money, and speak as «usted»', () => {
        const es = PAID_PLANS.es.body.join(' ');
        expect(`${es} ${PAID_PLANS.en.body.join(' ')}`).not.toMatch(/\$|MXN|\bpesos\b|\d+ ?%/);
        expect(es).not.toMatch(/\b(tú|tu|tus|puedes|tienes|pagas|cancelas|eliges)\b/i);
    });
});
