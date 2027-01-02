import { readdirSync, readFileSync, statSync } from 'node:fs';
import { join } from 'node:path';
import { render } from '@testing-library/react';
import { beforeEach, describe, expect, it, vi } from 'vitest';

vi.mock('next/link', () => ({
    default: ({ children, href }: { children: React.ReactNode; href: string }) => <a href={href}>{children}</a>,
}));
vi.mock('@tezca/ui', () => ({
    Card: ({ children }: { children: React.ReactNode }) => <div>{children}</div>,
    CardContent: ({ children }: { children: React.ReactNode }) => <div>{children}</div>,
    Badge: ({ children }: { children: React.ReactNode }) => <span>{children}</span>,
    Button: ({ children }: { children: React.ReactNode }) => <div>{children}</div>,
}));
vi.mock('@/components/DevApiCta', () => ({ DevApiCta: () => null }));
vi.mock('@/components/LanguageToggle', () => ({ LanguageToggle: () => null }));
vi.mock('@/components/coverage/CoverageDashboard', () => ({ CoverageDashboard: () => null }));
const readShared = vi.fn();
vi.mock('@/lib/shared-read', () => ({ readShared: (path: string) => readShared(path) }));

import AcercaDePage from '@/app/acerca-de/page';
import CoberturaPage from '@/app/cobertura/page';
import ContribuirPage from '@/app/contribuir/page';
import ConvocatoriaPage from '@/app/convocatoria/page';
import DesarrolladoresPage from '@/app/desarrolladores/page';

type Page = (props: { searchParams: Promise<{ lang?: string }> }) => Promise<React.JSX.Element>;
async function textOf(page: Page, lang: string) {
    const { container } = render(await page({ searchParams: Promise.resolve({ lang }) }));
    return container;
}

/** Ruling TZS-4: what the audit could not prove comes out, and sizes are counted, never written. */
describe('what Tezca says about itself', () => {
    beforeEach(() => readShared.mockResolvedValue({ total_laws: 30574, total_articles: 1258101 }));

    it.each([
        ['desarrolladores', DesarrolladoresPage],
        ['contribuir', ContribuirPage],
        ['convocatoria', ConvocatoriaPage],
    ] as [string, Page][])('%s gives the size the API counts', async (_name, page) => {
        expect(await textOf(page, 'es')).toHaveTextContent('30,574 leyes registradas y 1,258,101 artículos');
        expect(await textOf(page, 'en')).toHaveTextContent('30,574 laws on record and 1,258,101 articles');
        expect(await textOf(page, 'nah')).toHaveTextContent('30,574 tenahuatilli ihuan 1,258,101 tlanahuatilli');
    });

    it.each([
        ['desarrolladores', DesarrolladoresPage],
        ['contribuir', ContribuirPage],
        ['convocatoria', ConvocatoriaPage],
    ] as [string, Page][])('%s gives no size when it could not be counted', async (_name, page) => {
        readShared.mockResolvedValue(null);
        const container = await textOf(page, 'es');
        expect(container).toHaveTextContent('leyes y artículos');
        expect(container).not.toHaveTextContent(/\{size\}|leyes registradas/);
    });

    it('the coverage page says its counts are read when it opens', async () => {
        expect(await textOf(CoberturaPage, 'es')).toHaveTextContent('Los conteos se leen cada vez que abres esta página.');
    });

    it('the About page claims no fidelity, no State and no daily update', async () => {
        for (const lang of ['es', 'en', 'nah']) {
            const container = await textOf(AcercaDePage, lang);
            expect(container).not.toHaveTextContent(
                /fidelidad absoluta|absolute fidelity|Estado mexicano|Mexican State|producto comercial|commercial product|diaria vía|daily via|Mōztla yancuīc|ahmo cē tlanamacaliztli/,
            );
        }
        const es = await textOf(AcercaDePage, 'es');
        expect(es).toHaveTextContent('Tezca es un proyecto independiente, no una página del gobierno.');
        expect(es).toHaveTextContent('el texto que vale es el de la publicación oficial.');
    });

    it('the About page in Náhuatl shows those two paragraphs in Spanish, and marks them', async () => {
        const container = await textOf(AcercaDePage, 'nah');
        const spanish = [...container.querySelectorAll('p[lang="es"]')].map((p) => p.textContent);
        expect(spanish).toHaveLength(2);
        expect(spanish[1]).toContain('no una página del gobierno');
    });

    it('no page writes the size of the library by hand, nor says it is updated every day', () => {
        const files = (dir: string): string[] =>
            readdirSync(dir).flatMap((name) => {
                const path = join(dir, name);
                return statSync(path).isDirectory() ? files(path) : /\.tsx?$/.test(name) ? [path] : [];
            });
        const claim = /\d{2},\d{3}\+? (leyes|laws|federal|tenahuatilli)|3\.5 (mill|M\+)|actualizado diariamente|updated daily/i;
        // Comments may tell how many laws there were when something was decided.
        const withoutComments = (code: string) => code.replace(/\/\*[\s\S]*?\*\/|^\s*\/\/.*$/gm, '');
        const found = ['app', 'components', 'lib']
            .flatMap((dir) => files(join(process.cwd(), dir)))
            .filter((path) => claim.test(withoutComments(readFileSync(path, 'utf-8'))));
        expect(found).toEqual([]);
    });
});
