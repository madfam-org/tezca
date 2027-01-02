import { render, screen } from '@testing-library/react';
import { describe, it, expect, vi, beforeEach } from 'vitest';

// Mock next/link
vi.mock('next/link', () => ({
    default: ({ children, href, ...props }: { children: React.ReactNode; href: string; [key: string]: unknown }) => (
        <a href={href} {...props}>{children}</a>
    ),
}));

// Mock @tezca/ui
vi.mock('@tezca/ui', () => ({
    Badge: ({ children }: { children: React.ReactNode }) => <span>{children}</span>,
    Card: ({ children, className }: { children: React.ReactNode; className?: string }) => (
        <div data-testid="card" className={className}>{children}</div>
    ),
    CardContent: ({ children, className }: { children: React.ReactNode; className?: string }) => (
        <div className={className}>{children}</div>
    ),
}));

const chosen = vi.hoisted(() => ({ lang: undefined as string | undefined }));
vi.mock('next/headers', () => ({
    cookies: async () => ({ get: () => (chosen.lang ? { value: chosen.lang } : undefined) }),
    headers: async () => new Headers({ 'x-forwarded-for': '203.0.113.7' }),
}));

// Mock global fetch
const mockFetch = vi.fn();
global.fetch = mockFetch;

// Import after mocks
import CategoriesIndexPage from '@/app/categorias/page';
import CategoryDetailPage, { generateMetadata } from '@/app/categorias/[category]/page';
import { resetSharedReads } from '@/lib/shared-read';

const mockCategories = [
    { category: 'civil', count: 120, label: 'Civil' },
    { category: 'penal', count: 85, label: 'Penal' },
    { category: 'fiscal', count: 60, label: 'Fiscal' },
    { category: 'laboral', count: 45, label: 'Laboral' },
];

describe('CategoriesIndexPage (/categorias)', () => {
    beforeEach(() => {
        mockFetch.mockReset();
        resetSharedReads();
    });

    it('renders category cards with counts from API', async () => {
        mockFetch.mockResolvedValue({
            ok: true,
            json: () => Promise.resolve(mockCategories),
        });

        const Page = await CategoriesIndexPage({ searchParams: Promise.resolve({}) });
        render(Page);

        // Page title
        expect(screen.getByRole('heading', { level: 1, name: 'Categorías' })).toBeInTheDocument();

        // Subtitle
        expect(screen.getByText(/Explora la legislación mexicana por categoría/)).toBeInTheDocument();

        // Category names from CATEGORY_META (in Spanish)
        expect(screen.getByText('Civil')).toBeInTheDocument();
        expect(screen.getByText('Penal')).toBeInTheDocument();
        expect(screen.getByText('Fiscal')).toBeInTheDocument();
        expect(screen.getByText('Laboral')).toBeInTheDocument();

        // Counts displayed
        expect(screen.getByText(/120/)).toBeInTheDocument();
        expect(screen.getByText(/85/)).toBeInTheDocument();
    });

    it('adds up what the API files under its own English names', async () => {
        mockFetch.mockResolvedValue({
            ok: true,
            json: () => Promise.resolve([{ category: 'labor', count: 31, label: 'Labor' }, { category: 'laboral', count: 2, label: '' }]),
        });
        render(await CategoriesIndexPage({ searchParams: Promise.resolve({}) }));
        expect(screen.getByText(/33/)).toBeInTheDocument();
    });

    it('renders all hardcoded categories even without API data', async () => {
        mockFetch.mockResolvedValue({
            ok: true,
            json: () => Promise.resolve([]),
        });

        const Page = await CategoriesIndexPage({ searchParams: Promise.resolve({}) });
        render(Page);

        // All seven hardcoded categories should appear
        expect(screen.getByText('Civil')).toBeInTheDocument();
        expect(screen.getByText('Penal')).toBeInTheDocument();
        expect(screen.getByText('Mercantil')).toBeInTheDocument();
        expect(screen.getByText('Fiscal')).toBeInTheDocument();
        expect(screen.getByText('Laboral')).toBeInTheDocument();
        expect(screen.getByText('Administrativo')).toBeInTheDocument();
        expect(screen.getByText('Constitucional')).toBeInTheDocument();
    });

    it('generates correct links to category detail pages', async () => {
        mockFetch.mockResolvedValue({
            ok: true,
            json: () => Promise.resolve(mockCategories),
        });

        const Page = await CategoriesIndexPage({ searchParams: Promise.resolve({}) });
        render(Page);

        const civilLink = screen.getByText('Civil').closest('a');
        expect(civilLink).toHaveAttribute('href', '/categorias/civil');

        const penalLink = screen.getByText('Penal').closest('a');
        expect(penalLink).toHaveAttribute('href', '/categorias/penal');
    });

    it('falls back gracefully when fetch fails', async () => {
        mockFetch.mockRejectedValue(new Error('Network error'));

        const Page = await CategoriesIndexPage({ searchParams: Promise.resolve({}) });
        render(Page);

        // Should still render the page with hardcoded categories, just no counts
        expect(screen.getByRole('heading', { level: 1, name: 'Categorías' })).toBeInTheDocument();
        expect(screen.getByText('Civil')).toBeInTheDocument();
        expect(screen.getByText('Penal')).toBeInTheDocument();
    });

    it('falls back gracefully when fetch returns non-OK', async () => {
        mockFetch.mockResolvedValue({
            ok: false,
            status: 500,
            json: () => Promise.resolve([]),
        });

        const Page = await CategoriesIndexPage({ searchParams: Promise.resolve({}) });
        render(Page);

        // Page renders with categories but without counts
        expect(screen.getByText('Civil')).toBeInTheDocument();
        expect(screen.getByText('Constitucional')).toBeInTheDocument();
    });

    it('does not render unknown API-only categories', async () => {
        mockFetch.mockResolvedValue({
            ok: true,
            json: () => Promise.resolve([
                ...mockCategories,
                { category: 'Ley_organica', count: 10, label: 'Ley_organica' },
                { category: 'Codigo', count: 5, label: 'Codigo' },
            ]),
        });

        const Page = await CategoriesIndexPage({ searchParams: Promise.resolve({}) });
        render(Page);

        // Only 7 curated categories should render, not raw DB types
        const cards = screen.getAllByTestId('card');
        expect(cards.length).toBe(7);
        expect(screen.queryByText('Ley_organica')).not.toBeInTheDocument();
        expect(screen.queryByText('Codigo')).not.toBeInTheDocument();
    });

    it('displays singular form for count=1', async () => {
        mockFetch.mockResolvedValue({
            ok: true,
            json: () => Promise.resolve([
                { category: 'civil', count: 1, label: 'Civil' },
            ]),
        });

        const Page = await CategoriesIndexPage({ searchParams: Promise.resolve({}) });
        render(Page);

        // Should show "1 ley" not "1 leyes"
        expect(screen.getByText(/^1 ley$/)).toBeInTheDocument();
    });

    it('renders breadcrumb navigation', async () => {
        mockFetch.mockResolvedValue({
            ok: true,
            json: () => Promise.resolve(mockCategories),
        });

        const Page = await CategoriesIndexPage({ searchParams: Promise.resolve({}) });
        render(Page);

        const breadcrumbNav = screen.getByRole('navigation', { name: 'Breadcrumb' });
        expect(breadcrumbNav).toBeInTheDocument();

        expect(screen.getByText('Inicio')).toBeInTheDocument();
    });
});

describe('CategoryDetailPage (/categorias/<area>)', () => {
    const laws = {
        count: 1, next: null, previous: null,
        results: [{ id: 'lft', name: 'Ley Federal del Trabajo', tier: 'federal', category: 'labor', status: 'vigente' }],
    };
    const open = (category: string, page?: string) =>
        CategoryDetailPage({ params: Promise.resolve({ category }), searchParams: Promise.resolve({ page }) });

    beforeEach(() => {
        mockFetch.mockReset();
        resetSharedReads();
        vi.spyOn(console, 'warn').mockImplementation(() => {});
    });

    it('asks under the name the API uses, with the address of the reader', async () => {
        mockFetch.mockResolvedValue({ ok: true, json: async () => laws });
        render(await open('laboral'));
        expect(screen.getByText('Ley Federal del Trabajo')).toBeInTheDocument();
        const [url, init] = mockFetch.mock.calls[0];
        expect(url).toContain('/laws/?category=laboral,labor&page=1&');
        expect(init.headers['X-Forwarded-For']).toBe('203.0.113.7');
        expect(init.headers.Origin).toBe('https://tezca.mx');
    });

    it('asks once for all readers, and keeps the last answer when a refresh fails', async () => {
        vi.useFakeTimers({ toFake: ['Date'] });
        mockFetch.mockResolvedValueOnce({ ok: true, json: async () => laws });
        await open('laboral');
        await open('laboral');
        expect(mockFetch).toHaveBeenCalledTimes(1);

        vi.setSystemTime(Date.now() + 2 * 60 * 60 * 1000);
        mockFetch.mockResolvedValue({ ok: false, status: 429 });
        render(await open('laboral'));
        expect(mockFetch).toHaveBeenCalledTimes(2);
        expect(screen.getByText('Ley Federal del Trabajo')).toBeInTheDocument();
        vi.useRealTimers();
    });

    it('speaks the language the reader chose', async () => {
        mockFetch.mockResolvedValue({ ok: true, json: async () => laws });
        chosen.lang = 'en';
        render(await open('laboral'));
        chosen.lang = undefined;
        expect(screen.getByRole('heading', { level: 1, name: 'Labor' })).toBeInTheDocument();
        expect(screen.queryByText('Laboral')).not.toBeInTheDocument();
    });

    it('says that it failed when nothing was ever read', async () => {
        mockFetch.mockResolvedValue({ ok: false, status: 429 });
        render(await open('laboral'));
        expect(screen.getByText('Error al cargar las leyes')).toBeInTheDocument();
    });

    it('names its own main address, page included', async () => {
        const canonical = async (category: string, page?: string) =>
            (await generateMetadata({
                params: Promise.resolve({ category }), searchParams: Promise.resolve({ page }),
            })).alternates?.canonical;
        expect(await canonical('fiscal')).toBe('/categorias/fiscal');
        expect(await canonical('fiscal', '2')).toBe('/categorias/fiscal?page=2');
        expect(await canonical('resoluci%C3%B3n')).toBe('/categorias/resoluci%C3%B3n');
    });
});
