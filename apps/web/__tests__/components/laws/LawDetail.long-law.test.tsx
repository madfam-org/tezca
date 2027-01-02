import type React from 'react';
import { act, cleanup, fireEvent, render, screen, waitFor, within } from '@testing-library/react';
import { beforeEach, describe, expect, it, vi } from 'vitest';
import { LawDetail } from '@/components/laws/LawDetail';
import { LanguageProvider } from '@/components/providers/LanguageContext';
import { api } from '@/lib/api';
import { idsOfPage } from '@/lib/law-pages';
import { makeLawApiResponse } from '../../fixtures/mockFactories';

/**
 * A law of 1,030 articles, three pages, drawn with the real viewer and the real
 * table of contents. A link to an article past the 500th used to open at the top.
 */
const LAW_IDS = [...Array.from({ length: 1027 }, (_, i) => String(i + 1)), 'T-1', 'T-2', 'T-R2-1'];
const FAR = '1020';

vi.mock('@/lib/api', () => ({
    api: {
        getLawDetail: vi.fn(),
        getLawArticles: vi.fn(),
        getBatchArticleReferences: vi.fn(),
    },
}));

const inView = { current: false };
vi.mock('react-intersection-observer', () => ({
    useInView: () => ({ ref: () => {}, inView: inView.current }),
}));

vi.mock('@/components/laws/LawHeader', () => ({ LawHeader: () => null }));
vi.mock('@/components/laws/ArticleSearch', () => ({ ArticleSearch: () => null }));
vi.mock('@/components/laws/RelatedLaws', () => ({ RelatedLaws: () => null }));
vi.mock('@/components/laws/CrossReferencePanel', () => ({ CrossReferencePanel: () => null }));
vi.mock('@/components/graph/LawGraphContainer', () => ({ LawGraphContainer: () => null }));
vi.mock('@/components/laws/VersionTimeline', () => ({ VersionTimeline: () => null }));
vi.mock('@/components/laws/AnnotationPanel', () => ({ AnnotationPanel: () => null }));
vi.mock('@/components/laws/AlertButton', () => ({ AlertButton: () => null }));
vi.mock('@/components/laws/KeyboardShortcuts', () => ({ KeyboardShortcuts: () => null }));
vi.mock('@/components/Breadcrumbs', () => ({ Breadcrumbs: () => null }));
vi.mock('@/components/FontSizeControl', () => ({ FontSizeControl: () => null }));
vi.mock('@/components/ConversionBanner', () => ({ ConversionBanner: () => null }));
vi.mock('@/components/RecentlyViewed', () => ({ recordLawView: vi.fn() }));

function page(n: number) {
    return {
        law_id: 'lft',
        law_name: 'Ley Federal del Trabajo',
        total: LAW_IDS.length,
        articles: idsOfPage(LAW_IDS, n).map((id) => ({ article_id: id, text: `Texto de ${id}.` })),
        article_ids: LAW_IDS,
    };
}

function served() {
    return { articles: page(1).articles, total: LAW_IDS.length, complete: true, articleIds: LAW_IDS };
}

async function open(hash: string, ui: React.ReactElement = <LawDetail lawId="lft" />) {
    window.history.replaceState(null, '', `/leyes/lft${hash}`);
    await act(async () => {
        render(<LanguageProvider>{ui}</LanguageProvider>);
    });
}

const article = (id: string) => document.getElementById(`article-${id}`);
/** The button of a folded page. By text: a search by role reads the name of every button of the law, for seconds. */
const folded = (label: string | RegExp) => screen.queryByText(label, { selector: 'button' });
const pagesAskedFor = () => vi.mocked(api.getLawArticles).mock.calls.map(([, n]) => n ?? 1);

// Each test draws hundreds of articles: on a busy machine the first one needs more than five seconds.
describe('a law of more than one page', { timeout: 20_000 }, () => {
    const scrolled: { id: string; behavior?: string }[] = [];

    beforeEach(() => {
        vi.clearAllMocks();
        inView.current = false;
        scrolled.length = 0;
        Element.prototype.scrollIntoView = function (this: Element, options?: boolean | ScrollIntoViewOptions) {
            scrolled.push({ id: this.id, behavior: (options as ScrollIntoViewOptions)?.behavior });
        };
        vi.mocked(api.getLawDetail).mockResolvedValue(makeLawApiResponse({ id: 'lft' }));
        vi.mocked(api.getLawArticles).mockImplementation(async (_law, n = 1) => page(n));
        vi.mocked(api.getBatchArticleReferences).mockResolvedValue({});
    });

    it('opens at an article past the 500th, reading only the page that holds it', async () => {
        await open(`#article-${FAR}`, <LawDetail lawId="lft" served={served()} />);

        expect(article(FAR)).toHaveTextContent(`Texto de ${FAR}.`);
        expect(scrolled[0]).toEqual({ id: `article-${FAR}`, behavior: 'instant' });
        expect(pagesAskedFor()).toEqual([3]);
    });

    it('opens there too when the browser reads the first page itself', async () => {
        await open('#article-T-R2-1');

        expect(article('T-R2-1')).toBeInTheDocument();
        expect(scrolled.at(-1)?.id).toBe('article-T-R2-1');
        expect(pagesAskedFor()).toEqual([1, 3]);
    });

    it('still opens at an article of the first page, and reads nothing more', async () => {
        await open('#article-74', <LawDetail lawId="lft" served={served()} />);

        expect(scrolled.at(-1)?.id).toBe('article-74');
        expect(api.getLawArticles).not.toHaveBeenCalled();
    });

    it('opens as before when the address names no article of the law', async () => {
        await open('#article-5000', <LawDetail lawId="lft" served={served()} />);

        expect(article('1')).toBeInTheDocument();
        expect(scrolled).toEqual([]);
        expect(api.getLawArticles).not.toHaveBeenCalled();
    });

    it('keeps the articles between in their place, behind a button', async () => {
        await open(`#article-${FAR}`, <LawDetail lawId="lft" served={served()} />);

        const button = folded('Mostrar los artículos 501 a 1000')!;
        expect(article('500')!.compareDocumentPosition(button)).toBe(Node.DOCUMENT_POSITION_FOLLOWING);
        expect(button.compareDocumentPosition(article('1001')!)).toBe(Node.DOCUMENT_POSITION_FOLLOWING);
        expect(article('750')).toBeNull();

        await act(async () => { fireEvent.click(button); });

        expect(article('750')).toBeInTheDocument();
        expect(article('750')!.parentElement).toHaveFocus();
        expect(folded(/^Mostrar los artículos/)).not.toBeInTheDocument();
        expect(pagesAskedFor()).toEqual([3, 2]);
    });

    it('lists every article in the table of contents and opens the one chosen', async () => {
        await open('', <LawDetail lawId="lft" served={served()} />);

        const contents = document.querySelector<HTMLElement>('nav[aria-label="Tabla de contenidos"]')!;
        expect(contents).toHaveTextContent('1030 elementos');
        expect(api.getLawArticles).not.toHaveBeenCalled();

        await act(async () => { fireEvent.click(within(contents).getByText('Artículo 750')); });

        await waitFor(() => expect(scrolled.at(-1)).toEqual({ id: 'article-750', behavior: 'instant' }));
        expect(window.location.hash).toBe('#article-750');
        expect(pagesAskedFor()).toEqual([2]);
    });

    it('follows a reference in the text to an article that is not loaded', async () => {
        vi.mocked(api.getBatchArticleReferences).mockResolvedValue({
            '1': {
                outgoing: [{
                    text: 'Texto', targetLawSlug: 'lft', targetArticle: FAR, fraction: null,
                    confidence: 0.9, startPos: 0, endPos: 5, targetUrl: `/leyes/lft#article-${FAR}`,
                }],
                incoming: [],
            },
        });
        await open('', <LawDetail lawId="lft" served={served()} />);

        await act(async () => { fireEvent.click(screen.getByText('Texto', { selector: 'a' })); });

        await waitFor(() => expect(scrolled.at(-1)?.id).toBe(`article-${FAR}`));
        expect(window.location.hash).toBe(`#article-${FAR}`);
    });

    it('follows the address when it changes in place', async () => {
        await open('', <LawDetail lawId="lft" served={served()} />);

        window.history.replaceState(null, '', '/leyes/lft#article-600');
        await act(async () => { window.dispatchEvent(new Event('hashchange')); });

        await waitFor(() => expect(scrolled.at(-1)?.id).toBe('article-600'));
    });

    it('says so when the page cannot be read, and asks again on request', async () => {
        vi.spyOn(console, 'error').mockImplementation(() => {});
        vi.mocked(api.getLawArticles).mockRejectedValueOnce(new Error('rate_limited'));

        await open(`#article-${FAR}`, <LawDetail lawId="lft" served={served()} />);

        expect(screen.getByText(/^No se pudieron cargar estos artículos/)).toHaveAttribute('role', 'alert');
        expect(article('1')).toBeInTheDocument();
        expect(new Set(scrolled.map(({ id }) => id)).size).toBe(1);

        await act(async () => {
            fireEvent.click(folded('Mostrar los artículos 1001 a T-R2-1')!);
        });

        expect(screen.queryByText(/^No se pudieron cargar/)).not.toBeInTheDocument();
        expect(article(FAR)).toBeInTheDocument();
    });

    it.each([
        ['stays at the article when the page grows above it', null, 4],
        ['leaves alone a reader who has scrolled since', 'wheel', 2],
        ['leaves alone a reader who has gone back since', 'popstate', 2],
    ])('%s', async (_what, move, scrolls) => {
        let grow = () => {};
        vi.stubGlobal('ResizeObserver', class {
            constructor(seen: () => void) { grow = seen; }
            observe() {}
            disconnect() {}
        });
        const nextFrame = () => act(() => new Promise<void>((done) => { requestAnimationFrame(() => done()); }));
        await open(`#article-${FAR}`, <LawDetail lawId="lft" served={served()} />);
        await nextFrame();

        if (move) window.dispatchEvent(new Event(move));
        grow();
        await nextFrame();

        // At once and again on the next frame: on landing, and when it holds.
        expect(scrolled).toEqual(Array(scrolls).fill({ id: `article-${FAR}`, behavior: 'instant' }));
        vi.unstubAllGlobals();
    });

    it('scrolls nothing once the reader has left the page', async () => {
        const frames: FrameRequestCallback[] = [];
        const frame = vi.spyOn(window, 'requestAnimationFrame').mockImplementation((run) => frames.push(run));
        await open(`#article-${FAR}`, <LawDetail lawId="lft" served={served()} />);
        expect(scrolled).toHaveLength(1);

        cleanup();
        frames.forEach((run) => run(0));
        frame.mockRestore();

        expect(frames).not.toHaveLength(0);
        expect(scrolled).toHaveLength(1);
    });

    it('leaves the first page\'s cross-references until the reader gets there', async () => {
        await open(`#article-${FAR}`, <LawDetail lawId="lft" served={served()} />);

        expect(vi.mocked(api.getBatchArticleReferences).mock.calls.map(([, ids]) => ids[0])).toEqual(['1001']);
    });

    it('shows a law as before when the API does not list its articles', async () => {
        vi.mocked(api.getLawArticles).mockResolvedValue({ ...page(1), article_ids: undefined });

        await open(`#article-${FAR}`);

        expect(article('500')).toBeInTheDocument();
        expect(folded(/^Mostrar los artículos/)).not.toBeInTheDocument();
    });
});
