'use client';

import { useLang } from '@/components/providers/LanguageContext';
import type { ServedLawText as Served } from '@/lib/law-text';
import { ARTICLE_WORDS, articleLabel } from './article-label';

/**
 * A law's text as the server read it, shown from the first byte of the page
 * until the reader's tools are ready, and the text a search engine or an
 * assistant reads.
 *
 * It is laid out as `ArticleViewer` lays an article out (same box, same
 * heading, same `id`), so the page does not move when the viewer takes its
 * place and a link to `#article-5` lands at once. It carries no tools: no
 * citation, no cross-references, no table of contents.
 */
export function ServedLawText({ served }: { served: Served }) {
    const { lang } = useLang();
    const words = ARTICLE_WORDS[lang];

    return (
        <div className="space-y-6">
            {served.articles.map((article) => {
                const label = articleLabel(article.article_id, words);
                return (
                    <article
                        key={article.article_id}
                        id={`article-${article.article_id}`}
                        aria-label={label}
                        className="scroll-mt-24 rounded-lg border bg-card p-4 sm:p-6 shadow-sm"
                    >
                        <h3 className="mb-4 font-heading text-lg font-semibold text-foreground">{label}</h3>
                        <p className="whitespace-pre-wrap leading-relaxed">{article.text}</p>
                    </article>
                );
            })}
        </div>
    );
}
