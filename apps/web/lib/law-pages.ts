import type { Article } from '@/components/laws/types';

/**
 * A long law in pages.
 *
 * The API gives a law's articles 500 at a time, and the page as served carries
 * the first 500. The labour law has 1,410: a link to its article 994 used to
 * open at the top, because that article was never in the page. The API now
 * says, for a law of more than one page, every article id in order
 * (`article_ids`), so the page that holds an article is known without asking
 * for the others.
 */
export const ARTICLES_PER_PAGE = 500;

const HASH_PREFIX = '#article-';

/** One page of a law after the first: shown, or folded until it is wanted. */
export interface LaterPage {
    page: number;
    /** The ids it holds, in the order of the law. */
    ids: string[];
    state: 'folded' | 'loading' | 'failed' | 'shown';
    /** Its articles, when `state` is `shown`. */
    articles: Article[];
}

/** The article a hash such as `#article-153-V` names, or null. */
export function articleIdFromHash(hash: string): string | null {
    if (!hash.startsWith(HASH_PREFIX)) return null;
    const id = hash.slice(HASH_PREFIX.length);
    try {
        return decodeURIComponent(id) || null;
    } catch {
        return id || null;
    }
}

/** The page (from 1) that holds an article, or null when the law has no such article. */
export function pageHolding(ids: readonly string[], articleId: string | null): number | null {
    if (!articleId) return null;
    const index = ids.indexOf(articleId);
    return index < 0 ? null : Math.floor(index / ARTICLES_PER_PAGE) + 1;
}

/** The ids of one page (from 1). */
export function idsOfPage(ids: readonly string[], page: number): string[] {
    return ids.slice((page - 1) * ARTICLES_PER_PAGE, page * ARTICLES_PER_PAGE);
}
