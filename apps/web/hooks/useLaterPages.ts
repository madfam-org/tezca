import { useCallback, useMemo, useRef, useState } from 'react';
import { api } from '@/lib/api';
import { ARTICLES_PER_PAGE, idsOfPage, type LaterPage } from '@/lib/law-pages';

type Held = Pick<LaterPage, 'state' | 'articles'>;

const FOLDED: Held = { state: 'folded', articles: [] };

/**
 * The pages of a law after its first, each asked for only when it is wanted:
 * an anonymous reader has ten requests a minute for everything the page does.
 *
 * `loadPage` never throws. A page that could not be read is marked `failed`
 * and can be asked for again.
 */
export function useLaterPages(
    lawId: string,
    articleIds: readonly string[],
): { laterPages: LaterPage[]; loadPage: (page: number) => Promise<void> } {
    const [held, setHeld] = useState<Record<number, Held>>({});
    const asked = useRef(new Set<number>());

    const loadPage = useCallback(async (page: number) => {
        if (page <= 1 || asked.current.has(page)) return;
        asked.current.add(page);
        setHeld((pages) => ({ ...pages, [page]: { state: 'loading', articles: [] } }));
        try {
            const body = await api.getLawArticles(lawId, page);
            if (body.degraded || !body.articles?.length) throw new Error(`no articles on page ${page}`);
            setHeld((pages) => ({ ...pages, [page]: { state: 'shown', articles: body.articles } }));
        } catch (err) {
            console.error(`Failed to fetch page ${page} of ${lawId}:`, err);
            asked.current.delete(page);
            setHeld((pages) => ({ ...pages, [page]: { state: 'failed', articles: [] } }));
        }
    }, [lawId]);

    const laterPages = useMemo(() => {
        const pages: LaterPage[] = [];
        for (let page = 2; (page - 1) * ARTICLES_PER_PAGE < articleIds.length; page += 1) {
            pages.push({ page, ids: idsOfPage(articleIds, page), ...(held[page] ?? FOLDED) });
        }
        return pages;
    }, [articleIds, held]);

    return { laterPages, loadPage };
}
