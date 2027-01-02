import type React from 'react';
import { render, screen, waitFor, act, fireEvent } from '@testing-library/react';
import { describe, it, expect, vi, beforeEach } from 'vitest';
import { LawDetail } from '@/components/laws/LawDetail';
import { LanguageProvider } from '@/components/providers/LanguageContext';
import { api } from '@/lib/api';
import {
    makeLawApiResponse,
    makeArticlesApiResponse,
    LONG_LAW_NAME,
    SPECIAL_CHARS_TEXT,
} from '../../fixtures/mockFactories';

// Mock API module
vi.mock('@/lib/api', () => ({
    api: {
        getLawDetail: vi.fn(),
        getLawArticles: vi.fn(),
    },
}));

// Mock child components as shallow renders to test data flow
vi.mock('@/components/laws/LawHeader', () => ({
    LawHeader: ({ law, version }: { law: Record<string, unknown>; version: Record<string, unknown> }) => (
        <div data-testid="law-header" data-law-name={law.name} data-pub-date={version?.publication_date} />
    ),
}));

vi.mock('@/components/laws/TableOfContents', () => ({
    TableOfContents: ({ articles }: { articles: unknown[] }) => (
        <div data-testid="toc" data-article-count={articles.length} />
    ),
}));

vi.mock('@/components/laws/ArticleViewer', () => ({
    ArticleViewer: ({ articles, lawId, cited }: { articles: unknown[]; lawId: string; cited?: { version?: { publication_date: string | null } } }) => (
        <div data-testid="article-viewer" data-article-count={articles.length} data-law-id={lawId} data-pub-date={cited?.version?.publication_date ?? ''} />
    ),
}));

vi.mock('@/components/laws/ArticleSearch', () => ({
    ArticleSearch: ({ lawId }: { lawId: string }) => (
        <div data-testid="article-search" data-law-id={lawId} />
    ),
}));

vi.mock('@/components/laws/KeyboardShortcuts', () => ({
    KeyboardShortcuts: () => null,
}));

vi.mock('@/components/laws/RelatedLaws', () => ({
    RelatedLaws: () => null,
}));

vi.mock('@/components/laws/CrossReferencePanel', () => ({
    CrossReferencePanel: ({ lawId }: { lawId: string }) => (
        <div data-testid="cross-ref-panel" data-law-id={lawId} />
    ),
}));

vi.mock('@/components/graph/LawGraphContainer', () => ({
    LawGraphContainer: ({ lawId }: { lawId: string }) => (
        <div data-testid="law-graph" data-law-id={lawId} />
    ),
}));

vi.mock('@/components/laws/VersionTimeline', () => ({
    VersionTimeline: ({ versions, repealed }: { versions: unknown[]; repealed?: boolean }) => (
        <div data-testid="version-timeline" data-version-count={versions.length} data-repealed={String(repealed)} />
    ),
}));

vi.mock('@/components/laws/AnnotationPanel', () => ({
    AnnotationPanel: () => null,
}));

vi.mock('@/components/laws/AlertButton', () => ({
    AlertButton: () => null,
}));

vi.mock('@/components/Breadcrumbs', () => ({
    Breadcrumbs: ({ lawName }: { lawName: string }) => (
        <div data-testid="breadcrumbs" data-law-name={lawName} />
    ),
}));

vi.mock('@/components/FontSizeControl', () => ({
    FontSizeControl: () => null,
}));

// A shallow skeleton that still shows what it is handed: the law's name and the text the server read.
vi.mock('@/components/skeletons/LawDetailSkeleton', () => ({
    LawDetailSkeleton: ({ head, text, pending = true }: { head?: { name: string }; text?: React.ReactNode; pending?: boolean }) => (
        <div data-testid="law-detail-skeleton" data-pending={String(pending)} data-has-text={String(Boolean(text))}>
            {head && <h1>{head.name}</h1>}
            {text}
        </div>
    ),
}));

vi.mock('@/components/RecentlyViewed', () => ({
    recordLawView: vi.fn(),
}));

function renderWithLang(ui: React.ReactElement) {
    return render(<LanguageProvider>{ui}</LanguageProvider>);
}

describe('LawDetail data flow', () => {
    beforeEach(() => {
        vi.mocked(api.getLawDetail).mockReset();
        vi.mocked(api.getLawArticles).mockReset();
        // Mock window.location.hash
        Object.defineProperty(window, 'location', {
            value: { hash: '', origin: 'http://localhost:3000', pathname: '/leyes/cpeum' },
            writable: true,
        });
        window.history.pushState = vi.fn();
    });

    it('renders loading skeleton initially', async () => {
        vi.mocked(api.getLawDetail).mockReturnValue(new Promise(() => {}));
        vi.mocked(api.getLawArticles).mockReturnValue(new Promise(() => {}));

        await act(async () => {
            renderWithLang(<LawDetail lawId="cpeum" />);
        });

        expect(screen.getByTestId('law-detail-skeleton')).toBeInTheDocument();
    });

    it('renders law name from API response', async () => {
        const lawData = makeLawApiResponse({ name: 'Constituci\u00f3n Pol\u00edtica' });
        const articlesData = makeArticlesApiResponse(5);
        vi.mocked(api.getLawDetail).mockResolvedValue(lawData);
        vi.mocked(api.getLawArticles).mockResolvedValue(articlesData);

        await act(async () => {
            renderWithLang(<LawDetail lawId="cpeum" />);
        });

        await waitFor(() => {
            const header = screen.getByTestId('law-header');
            expect(header).toHaveAttribute('data-law-name', 'Constituci\u00f3n Pol\u00edtica');
        });
    });

    it('handles missing name with empty string fallback', async () => {
        const lawData = makeLawApiResponse({ name: undefined as unknown as string });
        const articlesData = makeArticlesApiResponse(2);
        vi.mocked(api.getLawDetail).mockResolvedValue(lawData);
        vi.mocked(api.getLawArticles).mockResolvedValue(articlesData);

        await act(async () => {
            renderWithLang(<LawDetail lawId="cpeum" />);
        });

        await waitFor(() => {
            const header = screen.getByTestId('law-header');
            expect(header).toHaveAttribute('data-law-name', '');
        });
    });

    it('handles missing official_id with lawId fallback', async () => {
        const lawData = makeLawApiResponse({ official_id: undefined as unknown as string, id: undefined as unknown as string });
        const articlesData = makeArticlesApiResponse(2);
        vi.mocked(api.getLawDetail).mockResolvedValue(lawData);
        vi.mocked(api.getLawArticles).mockResolvedValue(articlesData);

        await act(async () => {
            renderWithLang(<LawDetail lawId="my-law" />);
        });

        // Should not crash — the fallback chain official_id ?? id ?? lawId applies
        await waitFor(() => {
            expect(screen.getByTestId('law-header')).toBeInTheDocument();
        });
    });

    it('passes all articles to ArticleViewer', async () => {
        const lawData = makeLawApiResponse();
        const articlesData = makeArticlesApiResponse(15);
        vi.mocked(api.getLawDetail).mockResolvedValue(lawData);
        vi.mocked(api.getLawArticles).mockResolvedValue(articlesData);

        await act(async () => {
            renderWithLang(<LawDetail lawId="cpeum" />);
        });

        await waitFor(() => {
            const viewer = screen.getByTestId('article-viewer');
            expect(viewer).toHaveAttribute('data-article-count', '15');
        });
    });

    it('renders with 150+ articles without truncation', async () => {
        const lawData = makeLawApiResponse();
        const articlesData = makeArticlesApiResponse(150);
        vi.mocked(api.getLawDetail).mockResolvedValue(lawData);
        vi.mocked(api.getLawArticles).mockResolvedValue(articlesData);

        await act(async () => {
            renderWithLang(<LawDetail lawId="cpeum" />);
        });

        await waitFor(() => {
            const viewer = screen.getByTestId('article-viewer');
            expect(viewer).toHaveAttribute('data-article-count', '150');
        });
    });

    it('renders with 0 articles', async () => {
        const lawData = makeLawApiResponse();
        const articlesData = makeArticlesApiResponse(0);
        vi.mocked(api.getLawDetail).mockResolvedValue(lawData);
        vi.mocked(api.getLawArticles).mockResolvedValue(articlesData);

        await act(async () => {
            renderWithLang(<LawDetail lawId="cpeum" />);
        });

        await waitFor(() => {
            const viewer = screen.getByTestId('article-viewer');
            expect(viewer).toHaveAttribute('data-article-count', '0');
        });
    });

    it('passes versions array to VersionTimeline', async () => {
        const versions = [
            { publication_date: '2024-06-06', dof_url: null, change_summary: null },
            { publication_date: '2023-01-01', dof_url: null, change_summary: 'Prev' },
            { publication_date: '2022-01-01', dof_url: null, change_summary: 'Older' },
        ];
        const lawData = makeLawApiResponse({ versions });
        const articlesData = makeArticlesApiResponse(5);
        vi.mocked(api.getLawDetail).mockResolvedValue(lawData);
        vi.mocked(api.getLawArticles).mockResolvedValue(articlesData);

        await act(async () => {
            renderWithLang(<LawDetail lawId="cpeum" />);
        });

        await waitFor(() => {
            const timeline = screen.getByTestId('version-timeline');
            expect(timeline).toHaveAttribute('data-version-count', '3');
        });
    });

    it.each([
        ['abrogada', 'true'],
        ['vigente', 'false'],
    ])('tells VersionTimeline whether the law is repealed: %s', async (status, repealed) => {
        vi.mocked(api.getLawDetail).mockResolvedValue(makeLawApiResponse({ status }));
        vi.mocked(api.getLawArticles).mockResolvedValue(makeArticlesApiResponse(5));

        await act(async () => {
            renderWithLang(<LawDetail lawId="cpeum" />);
        });

        await waitFor(() => {
            expect(screen.getByTestId('version-timeline')).toHaveAttribute('data-repealed', repealed);
        });
    });

    it('handles missing versions array', async () => {
        const lawData = makeLawApiResponse({ versions: undefined as unknown as [] });
        const articlesData = makeArticlesApiResponse(2);
        vi.mocked(api.getLawDetail).mockResolvedValue(lawData);
        vi.mocked(api.getLawArticles).mockResolvedValue(articlesData);

        await act(async () => {
            renderWithLang(<LawDetail lawId="cpeum" />);
        });

        await waitFor(() => {
            const timeline = screen.getByTestId('version-timeline');
            expect(timeline).toHaveAttribute('data-version-count', '0');
        });
    });

    it('renders error state on API failure', async () => {
        vi.mocked(api.getLawDetail).mockRejectedValue(new Error('Network error'));
        vi.mocked(api.getLawArticles).mockResolvedValue(makeArticlesApiResponse(0));

        await act(async () => {
            renderWithLang(<LawDetail lawId="cpeum" />);
        });

        await waitFor(() => {
            expect(screen.getByText('Error al cargar la ley')).toBeInTheDocument();
            expect(screen.getByText('Network error')).toBeInTheDocument();
        });
    });

    it('renders error state on articles API failure', async () => {
        vi.mocked(api.getLawDetail).mockResolvedValue(makeLawApiResponse());
        vi.mocked(api.getLawArticles).mockRejectedValue(new Error('Articles failed'));

        await act(async () => {
            renderWithLang(<LawDetail lawId="cpeum" />);
        });

        await waitFor(() => {
            expect(screen.getByText('Error al cargar la ley')).toBeInTheDocument();
        });
    });

    it('passes lawId to CrossReferencePanel and LawGraphContainer', async () => {
        const lawData = makeLawApiResponse();
        const articlesData = makeArticlesApiResponse(5);
        vi.mocked(api.getLawDetail).mockResolvedValue(lawData);
        vi.mocked(api.getLawArticles).mockResolvedValue(articlesData);

        await act(async () => {
            renderWithLang(<LawDetail lawId="ley-amparo" />);
        });

        await waitFor(() => {
            expect(screen.getByTestId('cross-ref-panel')).toHaveAttribute('data-law-id', 'ley-amparo');
            expect(screen.getByTestId('law-graph')).toHaveAttribute('data-law-id', 'ley-amparo');
        });
    });

    it('normalizes law data with all optional fields null', async () => {
        const lawData = makeLawApiResponse({
            official_id: 'test',
            name: 'Test',
            category: undefined as unknown as string,
            tier: undefined as unknown as string,
            state: null,
            status: undefined,
            last_verified: null,
            versions: [],
        });
        const articlesData = makeArticlesApiResponse(1);
        vi.mocked(api.getLawDetail).mockResolvedValue(lawData);
        vi.mocked(api.getLawArticles).mockResolvedValue(articlesData);

        await act(async () => {
            renderWithLang(<LawDetail lawId="test" />);
        });

        await waitFor(() => {
            expect(screen.getByTestId('law-header')).toBeInTheDocument();
        });
    });

    it('handles law with long name (500+ chars)', async () => {
        const lawData = makeLawApiResponse({ name: LONG_LAW_NAME });
        const articlesData = makeArticlesApiResponse(2);
        vi.mocked(api.getLawDetail).mockResolvedValue(lawData);
        vi.mocked(api.getLawArticles).mockResolvedValue(articlesData);

        await act(async () => {
            renderWithLang(<LawDetail lawId="long-name" />);
        });

        await waitFor(() => {
            const header = screen.getByTestId('law-header');
            expect(header.getAttribute('data-law-name')).toBe(LONG_LAW_NAME);
            expect(header.getAttribute('data-law-name')!.length).toBeGreaterThan(400);
        });
    });

    it('handles law with special characters in name', async () => {
        const lawData = makeLawApiResponse({ name: SPECIAL_CHARS_TEXT });
        const articlesData = makeArticlesApiResponse(2);
        vi.mocked(api.getLawDetail).mockResolvedValue(lawData);
        vi.mocked(api.getLawArticles).mockResolvedValue(articlesData);

        await act(async () => {
            renderWithLang(<LawDetail lawId="special" />);
        });

        await waitFor(() => {
            const header = screen.getByTestId('law-header');
            expect(header.getAttribute('data-law-name')).toBe(SPECIAL_CHARS_TEXT);
        });
    });

    it('passes correct version publication_date to ArticleViewer', async () => {
        const lawData = makeLawApiResponse({
            versions: [{ publication_date: '2024-06-06', dof_url: null, change_summary: null }],
        });
        const articlesData = makeArticlesApiResponse(3);
        vi.mocked(api.getLawDetail).mockResolvedValue(lawData);
        vi.mocked(api.getLawArticles).mockResolvedValue(articlesData);

        await act(async () => {
            renderWithLang(<LawDetail lawId="cpeum" />);
        });

        await waitFor(() => {
            const viewer = screen.getByTestId('article-viewer');
            expect(viewer).toHaveAttribute('data-pub-date', '2024-06-06');
        });
    });

    it('sets total from API response', async () => {
        const lawData = makeLawApiResponse();
        const articlesData = makeArticlesApiResponse(25, { total: 250 });
        vi.mocked(api.getLawDetail).mockResolvedValue(lawData);
        vi.mocked(api.getLawArticles).mockResolvedValue(articlesData);

        await act(async () => {
            renderWithLang(<LawDetail lawId="cpeum" />);
        });

        // The component stores total internally; verify TOC gets correct article count
        await waitFor(() => {
            const toc = screen.getByTestId('toc');
            expect(toc).toHaveAttribute('data-article-count', '25');
        });
    });

    it('shows degraded banner when articles API returns degraded', async () => {
        const lawData = makeLawApiResponse();
        const articlesData = makeArticlesApiResponse(0, { degraded: true });
        vi.mocked(api.getLawDetail).mockResolvedValue(lawData);
        vi.mocked(api.getLawArticles).mockResolvedValue(articlesData);

        await act(async () => {
            renderWithLang(<LawDetail lawId="cpeum" />);
        });

        await waitFor(() => {
            expect(screen.getByText('Los artículos no están disponibles temporalmente.')).toBeInTheDocument();
        });
    });

    it('dismisses degraded banner when X button is clicked', async () => {
        const lawData = makeLawApiResponse();
        const articlesData = makeArticlesApiResponse(0, { degraded: true });
        vi.mocked(api.getLawDetail).mockResolvedValue(lawData);
        vi.mocked(api.getLawArticles).mockResolvedValue(articlesData);

        await act(async () => {
            renderWithLang(<LawDetail lawId="cpeum" />);
        });

        await waitFor(() => {
            expect(screen.getByText('Los artículos no están disponibles temporalmente.')).toBeInTheDocument();
        });

        const dismissBtn = screen.getByLabelText('Cerrar');
        fireEvent.click(dismissBtn);

        expect(screen.queryByText('Los artículos no están disponibles temporalmente.')).not.toBeInTheDocument();
    });

    it('does not show degraded banner when articles are available', async () => {
        const lawData = makeLawApiResponse();
        const articlesData = makeArticlesApiResponse(5);
        vi.mocked(api.getLawDetail).mockResolvedValue(lawData);
        vi.mocked(api.getLawArticles).mockResolvedValue(articlesData);

        await act(async () => {
            renderWithLang(<LawDetail lawId="cpeum" />);
        });

        await waitFor(() => {
            expect(screen.getByTestId('article-viewer')).toBeInTheDocument();
        });
        expect(screen.queryByText('Los artículos no están disponibles temporalmente.')).not.toBeInTheDocument();
    });

    it('handles concurrent law and articles fetch', async () => {
        const lawData = makeLawApiResponse();
        const articlesData = makeArticlesApiResponse(10);
        vi.mocked(api.getLawDetail).mockResolvedValue(lawData);
        vi.mocked(api.getLawArticles).mockResolvedValue(articlesData);

        await act(async () => {
            renderWithLang(<LawDetail lawId="cpeum" />);
        });

        await waitFor(() => {
            expect(screen.getByTestId('law-header')).toBeInTheDocument();
            expect(screen.getByTestId('article-viewer')).toBeInTheDocument();
        });

        // Both API methods should have been called exactly once
        expect(api.getLawDetail).toHaveBeenCalledTimes(1);
        expect(api.getLawArticles).toHaveBeenCalledTimes(1);
    });
});

describe('LawDetail with the text the server read', () => {
    const served = {
        articles: [
            { article_id: '1', text: 'En los Estados Unidos Mexicanos todas las personas gozarán de los derechos humanos.' },
            { article_id: '2', text: 'La Nación Mexicana es única e indivisible.' },
        ],
        total: 2,
        complete: true,
    };
    const head = { name: 'Constitución Política de los Estados Unidos Mexicanos', labels: ['Constitución', 'Federal'] };

    beforeEach(() => {
        vi.clearAllMocks();
    });

    it('shows the law\'s text while the reader\'s tools load', () => {
        vi.mocked(api.getLawDetail).mockReturnValue(new Promise(() => {}));

        renderWithLang(<LawDetail lawId="cpeum" head={head} served={served} />);

        expect(screen.getByRole('heading', { level: 1 })).toHaveTextContent(head.name);
        expect(screen.getByRole('article', { name: 'Artículo 1' })).toHaveTextContent('todas las personas gozarán');
        expect(screen.getByRole('article', { name: 'Artículo 2' })).toHaveTextContent('única e indivisible');
        expect(screen.queryByTestId('article-viewer')).not.toBeInTheDocument();
    });

    it('does not ask for the articles the server already read', async () => {
        vi.mocked(api.getLawDetail).mockResolvedValue(makeLawApiResponse());

        await act(async () => {
            renderWithLang(<LawDetail lawId="cpeum" head={head} served={served} />);
        });

        await waitFor(() => {
            expect(screen.getByTestId('article-viewer')).toHaveAttribute('data-article-count', '2');
        });
        expect(screen.getByTestId('toc')).toHaveAttribute('data-article-count', '2');
        expect(api.getLawDetail).toHaveBeenCalledTimes(1);
        expect(api.getLawArticles).not.toHaveBeenCalled();
    });

    it('asks for the articles itself when the server\'s copy is not complete', async () => {
        vi.mocked(api.getLawDetail).mockResolvedValue(makeLawApiResponse());
        vi.mocked(api.getLawArticles).mockResolvedValue(makeArticlesApiResponse(10));

        await act(async () => {
            renderWithLang(<LawDetail lawId="cpeum" head={head} served={{ ...served, complete: false }} />);
        });

        await waitFor(() => {
            expect(screen.getByTestId('article-viewer')).toHaveAttribute('data-article-count', '10');
        });
        expect(api.getLawArticles).toHaveBeenCalledTimes(1);
    });

    // A reader over their allowance used to lose the page to an error screen.
    it('keeps the law\'s text on screen when the reader\'s tools cannot load', async () => {
        vi.spyOn(console, 'error').mockImplementation(() => {});
        vi.mocked(api.getLawDetail).mockRejectedValue(new Error('API error: 429'));

        await act(async () => {
            renderWithLang(<LawDetail lawId="cpeum" head={head} served={served} />);
        });

        await waitFor(() => {
            expect(api.getLawDetail).toHaveBeenCalledTimes(1);
        });
        expect(screen.getByRole('article', { name: 'Artículo 1' })).toBeInTheDocument();
        expect(screen.getByRole('heading', { level: 1 })).toHaveTextContent(head.name);
        expect(screen.queryByText('API error: 429')).not.toBeInTheDocument();
        // Nothing still promises to load.
        expect(screen.getByTestId('law-detail-skeleton')).toHaveAttribute('data-pending', 'false');
    });

    it.each([
        ['with the text the server read', { head, served }, true],
        ['with nothing else to show', {}, false],
    ])('tells a reader at the limit how long to wait, %s', async (_case, props, showsText) => {
        vi.spyOn(console, 'error').mockImplementation(() => {});
        vi.mocked(api.getLawDetail).mockRejectedValue(
            Object.assign(new Error('rate_limited'), { status: 429, retryAfter: 90 }),
        );
        vi.mocked(api.getLawArticles).mockResolvedValue(makeArticlesApiResponse(0));

        renderWithLang(<LawDetail lawId="cpeum" {...props} />);

        expect(await screen.findByRole('alert')).toHaveTextContent(
            'Llegaste al límite de consultas. Podrás seguir en 2 min.',
        );
        expect(screen.queryByText(/No se encontró|rate_limited/)).not.toBeInTheDocument();
        expect(Boolean(screen.queryByRole('article', { name: 'Artículo 1' }))).toBe(showsText);
    });

    it('falls back to the placeholders when the server read no article', () => {
        vi.mocked(api.getLawDetail).mockReturnValue(new Promise(() => {}));
        vi.mocked(api.getLawArticles).mockReturnValue(new Promise(() => {}));

        const { container } = renderWithLang(
            <LawDetail lawId="cpeum" head={head} served={{ articles: [], total: 0, complete: true }} />,
        );

        expect(container.querySelectorAll('article')).toHaveLength(0);
        expect(screen.getByTestId('law-detail-skeleton')).toHaveAttribute('data-has-text', 'false');
    });
});
