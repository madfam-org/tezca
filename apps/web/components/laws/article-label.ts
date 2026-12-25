import type { Lang } from '@/components/providers/LanguageContext';

/** The words an article's heading is made of, per language. */
export const ARTICLE_WORDS: Record<Lang, { articlePrefix: string; fullText: string }> = {
    es: { articlePrefix: 'Artículo', fullText: 'Texto Completo' },
    en: { articlePrefix: 'Article', fullText: 'Full Text' },
    nah: { articlePrefix: 'Tlanahuatilli', fullText: 'Mochi Tlahcuilōlli' },
};

/**
 * The heading of one article: «Artículo 5», the id as it is when it already
 * says «Artículo», or «Texto Completo» for a law kept as a single text.
 */
export function articleLabel(
    articleId: string,
    words: { articlePrefix: string; fullText: string },
): string {
    if (articleId === 'texto_completo' || articleId === 'full_text') return words.fullText;
    if (/^Art[ií]culo/i.test(articleId)) return articleId;
    return `${words.articlePrefix} ${articleId}`;
}
