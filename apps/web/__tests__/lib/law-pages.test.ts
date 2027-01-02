import { describe, expect, it } from 'vitest';
import { ARTICLES_PER_PAGE, articleIdFromHash, idsOfPage, pageHolding } from '@/lib/law-pages';

const ids = Array.from({ length: 1410 }, (_, i) => String(i + 1));

describe('lib/law-pages', () => {
    it.each([
        ['#article-994', '994'],
        ['#article-153-F-Bis', '153-F-Bis'],
        ['#article-T-R2-1', 'T-R2-1'],
        ['#article-%C3%9ANICO', 'ÚNICO'],
        ['#article-100%', '100%'],
    ])('reads the article %s names', (hash, id) => {
        expect(articleIdFromHash(hash)).toBe(id);
    });

    it.each(['', '#', '#article-', '#notas'])('reads no article in «%s»', (hash) => {
        expect(articleIdFromHash(hash)).toBeNull();
    });

    it.each([['1', 1], ['500', 1], ['501', 2], ['1000', 2], ['1001', 3], ['1410', 3]])(
        'finds article %s on page %i',
        (id, page) => {
            expect(pageHolding(ids, id)).toBe(page);
            expect(idsOfPage(ids, page)).toContain(id);
        },
    );

    it('finds no page for an article the law does not have', () => {
        expect(pageHolding(ids, '1411')).toBeNull();
        expect(pageHolding(ids, null)).toBeNull();
        expect(pageHolding([], '1')).toBeNull();
    });

    it('puts every article on exactly one page', () => {
        expect([1, 2, 3].flatMap((page) => idsOfPage(ids, page))).toEqual(ids);
        expect(idsOfPage(ids, 1)).toHaveLength(ARTICLES_PER_PAGE);
    });
});
