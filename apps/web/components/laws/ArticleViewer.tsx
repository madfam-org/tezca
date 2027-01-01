'use client';

import { memo, useCallback, useEffect, useLayoutEffect, useMemo, useRef, useState } from 'react';
import type { Article } from "@tezca/lib";
import { Link as LinkIcon, Check, Quote, BookOpen } from 'lucide-react';
import { Card } from "@tezca/ui";
import { cn } from "@tezca/lib";
import { useInView } from 'react-intersection-observer';
import { FoldedArticles } from './FoldedArticles';
import { LinkifiedArticle } from './LinkifiedArticle';
import { useLang, LOCALE_MAP, type Lang } from '@/components/providers/LanguageContext';
import { useBatchCrossRefs, type BatchCrossRefs } from '@/hooks/useBatchCrossRefs';
import type { CrossReferenceData } from '@/lib/api';
import type { LaterPage } from '@/lib/law-pages';
import { COPY_FEEDBACK_DURATION_MS, SCROLL_INTO_VIEW_DEBOUNCE_MS } from '@/lib/constants';
import { ARTICLE_WORDS, articleLabel as labelOf } from './article-label';

const content = {
    es: {
        noArticles: 'No hay artículos disponibles para visualizar.',
        ...ARTICLE_WORDS.es,
        copyLink: 'Copiar enlace directo al artículo',
        copyLinkShort: 'Copiar enlace directo',
        copyCitation: 'Copiar cita legal',
        copyCitationBibtex: 'Copiar cita BibTeX',
        citationCopied: 'Cita copiada',
        bibtexCopied: 'BibTeX copiado',
        linkCopied: 'Enlace copiado',
    },
    en: {
        noArticles: 'No articles available to display.',
        ...ARTICLE_WORDS.en,
        copyLink: 'Copy direct link to article',
        copyLinkShort: 'Copy direct link',
        copyCitation: 'Copy legal citation',
        copyCitationBibtex: 'Copy BibTeX citation',
        citationCopied: 'Citation copied',
        bibtexCopied: 'BibTeX copied',
        linkCopied: 'Link copied',
    },
    nah: {
        noArticles: 'Ahmo oncah tlanahuatilli ic tlachiyaliztli.',
        ...ARTICLE_WORDS.nah,
        copyLink: 'Xiccopīna tlanahuatilli tlahcuilōltzintli',
        copyLinkShort: 'Xiccopīna tlahcuilōltzintli',
        copyCitation: 'Xiccopīna tlanāhuatīlli',
        copyCitationBibtex: 'Xiccopīna BibTeX',
        citationCopied: 'Ōmocopīnac',
        bibtexCopied: 'BibTeX ōmocopīnac',
        linkCopied: 'Tlahcuilōltzintli ōmocopīnac',
    },
};

const NO_PAGES: LaterPage[] = [];

/** What a reader does to move about the page. */
const READER_MOVES = ['wheel', 'touchstart', 'pointerdown', 'keydown', 'popstate'] as const;

interface ArticleViewerProps {
    /** The law's articles, or the first page of them when it has more. */
    articles: Article[];
    /** The pages after the first: shown, or folded behind a button. */
    laterPages?: LaterPage[];
    onShowPage?: (page: number) => void;
    activeArticle: string | null;
    lawId: string;
    lawName?: string;
    publicationDate?: string | null;
    tier?: string;
}

export function ArticleViewer({
    articles,
    laterPages = NO_PAGES,
    onShowPage,
    activeArticle,
    lawId,
    lawName,
    publicationDate,
    tier,
}: ArticleViewerProps) {
    const { lang } = useLang();
    const t = content[lang];
    const articleDomRefs = useRef<Record<string, HTMLElement | null>>({});
    const foldDomRefs = useRef<Record<number, HTMLElement | null>>({});
    const scrollingRef = useRef(false);
    // True while the article asked for is not on screen yet: it is then jumped to.
    const waitingRef = useRef(true);
    // What the page last scrolled to, held in place until the reader moves.
    const landedRef = useRef<HTMLElement | null>(null);
    // The reader landed on a later page: the first one is off screen.
    const [landedLater] = useState(() => laterPages.some((page) => page.state === 'shown'));
    // The page opened with its own button, which goes away: the keyboard's place moves to the articles.
    const [openedPage, setOpenedPage] = useState<number | null>(null);

    const setArticleRef = useCallback((id: string, el: HTMLElement | null) => {
        articleDomRefs.current[id] = el;
    }, []);

    const holder = activeArticle
        ? laterPages.find((page) => page.state !== 'shown' && page.ids.includes(activeArticle))
        : undefined;
    const holderPage = holder?.page;
    const holderFailed = holder?.state === 'failed';

    useEffect(() => {
        landedRef.current = null;
        if (!activeArticle) {
            waitingRef.current = false;
            return;
        }
        if (holderPage !== undefined && !holderFailed) {
            waitingRef.current = true;
            return;
        }
        // When its page could not be read, the reader is taken to the button that asks again.
        const el = holderPage === undefined
            ? articleDomRefs.current[activeArticle]
            : foldDomRefs.current[holderPage];
        if (!el) return;
        landedRef.current = el;
        if (waitingRef.current || !scrollingRef.current) {
            scrollingRef.current = true;
            // `auto` would glide too: the site's style makes every scroll smooth.
            el.scrollIntoView({ behavior: waitingRef.current ? 'instant' : 'smooth', block: 'start' });
            waitingRef.current = false;
            setTimeout(() => {
                scrollingRef.current = false;
            }, SCROLL_INTO_VIEW_DEBOUNCE_MS);
        }
    }, [activeArticle, holderPage, holderFailed]);

    // The cross-references arrive after the landing and make the articles above
    // taller, by thousands of pixels in a long law. A reader who has not moved
    // since is kept at the article; one who has is left alone.
    const holdLanding = useCallback(() => {
        const jump = () => landedRef.current?.scrollIntoView({ behavior: 'instant', block: 'start' });
        jump();
        // When the page was still gliding, Chromium adds what the glide had
        // left to the first jump, which also ends the glide.
        requestAnimationFrame(jump);
    }, []);

    useEffect(() => {
        const letGo = () => { landedRef.current = null; };
        READER_MOVES.forEach((move) => window.addEventListener(move, letGo, { capture: true, passive: true }));
        return () => READER_MOVES.forEach((move) => window.removeEventListener(move, letGo, { capture: true }));
    }, []);

    const shared = { lawId, lawName, publicationDate, tier, setArticleRef, onRefsDrawn: holdLanding };

    return (
        <div className="space-y-6 pb-20">
            {articles.length === 0 ? (
                <Card className="p-12 text-center text-muted-foreground">
                    {t.noArticles}
                </Card>
            ) : (
                <>
                    <ArticleGroup
                        {...shared}
                        articles={articles}
                        activeArticle={activeIn(articles, activeArticle)}
                        refsWhenSeen={landedLater}
                    />
                    {laterPages.map((page) => (page.state === 'shown' ? (
                        <ArticleGroup
                            key={page.page}
                            {...shared}
                            articles={page.articles}
                            activeArticle={activeIn(page.articles, activeArticle)}
                            takesFocus={openedPage === page.page}
                        />
                    ) : (
                        <FoldedArticles
                            key={page.page}
                            ids={page.ids}
                            state={page.state}
                            onShow={() => {
                                setOpenedPage(page.page);
                                onShowPage?.(page.page);
                            }}
                            ref={(el) => {
                                foldDomRefs.current[page.page] = el;
                            }}
                        />
                    )))}
                </>
            )}
        </div>
    );
}

/** The active article when it is one of these, so that the other groups need not draw again. */
function activeIn(articles: Article[], activeArticle: string | null): string | null {
    return articles.some((article) => article.article_id === activeArticle) ? activeArticle : null;
}

interface ArticleGroupProps extends Omit<ArticleViewerProps, 'laterPages' | 'onShowPage'> {
    setArticleRef: (id: string, el: HTMLElement | null) => void;
    /** Called once the cross-references are in the text, before the browser paints it. */
    onRefsDrawn: () => void;
    /** Ask for the cross-references only once the group is on screen. */
    refsWhenSeen?: boolean;
    /** Take the keyboard's focus when it appears, without moving the page. */
    takesFocus?: boolean;
}

/** One page of a law's articles, with their cross-references. */
const ArticleGroup = memo(function ArticleGroup({
    articles,
    activeArticle,
    lawId,
    lawName,
    publicationDate,
    tier,
    setArticleRef,
    onRefsDrawn,
    refsWhenSeen = false,
    takesFocus = false,
}: ArticleGroupProps) {
    const { lang } = useLang();
    const { ref, inView } = useInView({ triggerOnce: true, skip: !refsWhenSeen });
    const groupRef = useRef<HTMLDivElement | null>(null);
    const setGroupRef = useCallback((el: HTMLDivElement | null) => {
        groupRef.current = el;
        ref(el);
    }, [ref]);

    useEffect(() => {
        if (takesFocus) groupRef.current?.focus({ preventScroll: true });
    }, [takesFocus]);

    // Collect all article IDs once (stable reference via useMemo)
    const articleIds = useMemo(
        () => articles.map(a => a.article_id),
        [articles]
    );

    // Batch-fetch cross-references for every article of the group
    const { refs: batchRefs } = useBatchCrossRefs(!refsWhenSeen || inView ? lawId : undefined, articleIds);

    useLayoutEffect(() => {
        if (batchRefs.size > 0) onRefsDrawn();
    }, [batchRefs, onRefsDrawn]);

    return (
        <div ref={setGroupRef} tabIndex={-1} className="space-y-6 outline-none">
            {articles.map((article) => (
                <SingleArticle
                    key={article.article_id}
                    article={article}
                    lawId={lawId}
                    lawName={lawName}
                    publicationDate={publicationDate}
                    tier={tier}
                    isActive={activeArticle === article.article_id}
                    setRef={(el) => setArticleRef(article.article_id, el)}
                    lang={lang}
                    batchRefs={batchRefs}
                />
            ))}
        </div>
    );
});

function formatDofDate(dateStr: string | null | undefined, locale: string): string {
    if (!dateStr) return '';
    try {
        const date = new Date(dateStr);
        return `DOF ${date.toLocaleDateString(locale, { day: '2-digit', month: '2-digit', year: 'numeric' })}`;
    } catch (err) {
        console.error(err);
        return '';
    }
}

function buildCitationText(
    articleId: string,
    lawName: string,
    publicationDate: string | null | undefined,
    locale: string,
): string {
    const artNum = articleId.replace(/^Art[ií]culo\s*/i, '');
    const parts = [`Art. ${artNum}`, lawName];
    const dofDate = formatDofDate(publicationDate, locale);
    if (dofDate) parts.push(dofDate);
    return parts.join(', ');
}

function buildBibtexCitation(
    articleId: string,
    lawId: string,
    lawName: string,
    publicationDate: string | null | undefined,
    tier: string | undefined,
): string {
    const artNum = articleId.replace(/^Art[ií]culo\s*/i, '');
    const year = publicationDate ? new Date(publicationDate).getFullYear() : new Date().getFullYear();
    const key = `${lawId.replace(/[^a-zA-Z0-9]/g, '_')}_art${artNum}`;
    const jurisdiction = tier === 'state' ? 'Estatal' : tier === 'municipal' ? 'Municipal' : 'Federal';

    return `@misc{${key},
  title = {Art. ${artNum}, ${lawName}},
  author = {{Congreso de la Unión}},
  year = {${year}},
  howpublished = {${jurisdiction}},
  note = {Disponible en https://tezca.mx/leyes/${encodeURIComponent(lawId)}},
}`;
}

function SingleArticle({
    article,
    lawId,
    lawName,
    publicationDate,
    tier,
    isActive,
    setRef,
    lang,
    batchRefs,
}: {
    article: Article;
    lawId: string;
    lawName?: string;
    publicationDate?: string | null;
    tier?: string;
    isActive: boolean;
    setRef: (el: HTMLElement | null) => void;
    lang: Lang;
    batchRefs: Map<string, BatchCrossRefs>;
}) {
    const t = content[lang];
    const locale = LOCALE_MAP[lang];
    const [copiedState, setCopiedState] = useState<'none' | 'citation' | 'bibtex' | 'link'>('none');
    const { ref } = useInView({
        threshold: 0.5,
        triggerOnce: false
    });

    const clearCopied = () => setTimeout(() => setCopiedState('none'), COPY_FEEDBACK_DURATION_MS);

    const copyToClipboard = () => {
        const url = `${window.location.origin}${window.location.pathname}#article-${article.article_id}`;
        navigator.clipboard.writeText(url);
        setCopiedState('link');
        clearCopied();
    };

    const copyCitation = () => {
        const name = lawName || lawId;
        const citation = buildCitationText(article.article_id, name, publicationDate, locale);
        navigator.clipboard.writeText(citation);
        setCopiedState('citation');
        clearCopied();
    };

    const copyBibtex = () => {
        const name = lawName || lawId;
        const bibtex = buildBibtexCitation(article.article_id, lawId, name, publicationDate, tier);
        navigator.clipboard.writeText(bibtex);
        setCopiedState('bibtex');
        clearCopied();
    };

    const articleLabel = labelOf(article.article_id, t);

    return (
        <article
            id={`article-${article.article_id}`}
            ref={(el) => {
                setRef(el);
                ref(el);
            }}
            aria-label={articleLabel}
            className={cn(
                "group relative scroll-mt-24 rounded-lg border bg-card p-4 sm:p-6 shadow-sm transition-all",
                isActive ? "ring-2 ring-primary border-primary" : "hover:border-primary/50"
            )}
        >
            <div className="flex items-start justify-between mb-4">
                <h3 className="font-heading text-lg font-semibold text-foreground flex items-center gap-2">
                    {articleLabel}
                </h3>

                <div className="flex items-center gap-1 opacity-100 md:opacity-0 md:group-hover:opacity-100 focus-within:opacity-100 transition-all">
                    {/* Copy legal citation */}
                    <button
                        onClick={copyCitation}
                        className={cn(
                            "p-2 rounded-md transition-all",
                            copiedState === 'citation'
                                ? "bg-primary/10 text-primary"
                                : "bg-muted text-muted-foreground hover:bg-muted/80 hover:text-foreground"
                        )}
                        aria-label={t.copyCitation}
                        title={copiedState === 'citation' ? t.citationCopied : t.copyCitation}
                    >
                        {copiedState === 'citation' ? <Check className="w-4 h-4" /> : <Quote className="w-4 h-4" />}
                    </button>
                    {/* Copy BibTeX */}
                    <button
                        onClick={copyBibtex}
                        className={cn(
                            "p-2 rounded-md transition-all",
                            copiedState === 'bibtex'
                                ? "bg-primary/10 text-primary"
                                : "bg-muted text-muted-foreground hover:bg-muted/80 hover:text-foreground"
                        )}
                        aria-label={t.copyCitationBibtex}
                        title={copiedState === 'bibtex' ? t.bibtexCopied : t.copyCitationBibtex}
                    >
                        {copiedState === 'bibtex' ? <Check className="w-4 h-4" /> : <BookOpen className="w-4 h-4" />}
                    </button>
                    {/* Copy direct link */}
                    <button
                        onClick={copyToClipboard}
                        className={cn(
                            "p-2 rounded-md transition-all",
                            copiedState === 'link'
                                ? "bg-primary/10 text-primary"
                                : "bg-muted text-muted-foreground hover:bg-muted/80 hover:text-foreground"
                        )}
                        aria-label={t.copyLink}
                        title={copiedState === 'link' ? t.linkCopied : t.copyLinkShort}
                    >
                        {copiedState === 'link' ? <Check className="w-4 h-4" /> : <LinkIcon className="w-4 h-4" />}
                    </button>
                </div>
            </div>

            <LinkifiedArticle
                text={article.text}
                preloadedRefs={batchRefs.get(article.article_id)?.outgoing as CrossReferenceData[] | undefined}
            />
        </article>
    );
}
