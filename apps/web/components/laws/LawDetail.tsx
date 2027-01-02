'use client';

import { useState, useEffect, useRef, useMemo, useCallback, type MouseEvent } from 'react';
import { LawHeader } from './LawHeader';
import { TableOfContents } from './TableOfContents';
import { ArticleViewer } from './ArticleViewer';
import type { Law, LawVersion, LawDetailData } from './types';
import { useLang } from '@/components/providers/LanguageContext';
import { Breadcrumbs } from '@/components/Breadcrumbs';
import { FontSizeControl } from '@/components/FontSizeControl';
import { useLaterPages } from '@/hooks/useLaterPages';
import { api } from '@/lib/api';
import { articleIdFromHash, pageHolding } from '@/lib/law-pages';
import { limitMessage, waitAfter } from '@/lib/request-limit';
import { FailureNotice } from '@/components/FailureNotice';
import type { FontSize } from '@/components/FontSizeControl';
import { LawDetailSkeleton, type LawDetailHead } from '@/components/skeletons/LawDetailSkeleton';
import { ServedLawText } from './ServedLawText';
import type { ServedLawText as ServedText } from '@/lib/law-text';
import { ArticleSearch } from './ArticleSearch';
import { KeyboardShortcuts } from './KeyboardShortcuts';
import { RelatedLaws } from './RelatedLaws';
import { ConversionBanner } from '@/components/ConversionBanner';
import { CrossReferencePanel } from './CrossReferencePanel';
import { LawGraphContainer } from '@/components/graph/LawGraphContainer';
import { VersionTimeline } from './VersionTimeline';
import { AnnotationPanel } from './AnnotationPanel';
import { AlertButton } from './AlertButton';
import { recordLawView } from '@/components/RecentlyViewed';
import { List, MessageSquare, X } from 'lucide-react';

const content = {
    es: {
        loadLawError: 'No se pudo cargar la ley',
        loadArticlesError: 'No se pudieron cargar los artículos',
        unknownError: 'Error desconocido',
        errorTitle: 'Error al cargar la ley',
        notFound: 'No se encontró la información solicitada',
        backToSearch: 'Volver al buscador',
        showToc: 'Índice de contenidos',
        hideToc: 'Ocultar índice',
        articlesDegraded: 'Los artículos no están disponibles temporalmente.',
    },
    en: {
        loadLawError: 'Could not load the law',
        loadArticlesError: 'Could not load the articles',
        unknownError: 'Unknown error',
        errorTitle: 'Error loading the law',
        notFound: 'The requested information was not found',
        backToSearch: 'Back to search',
        showToc: 'Table of contents',
        hideToc: 'Hide contents',
        articlesDegraded: 'Articles are temporarily unavailable.',
    },
    nah: {
        loadLawError: 'Ahmo huelītic in tenahuatilli',
        loadArticlesError: 'Ahmo huelītic in tlanahuatilli',
        unknownError: 'Ahmo mati tlahtlacōlli',
        errorTitle: 'Tlahtlacōlli ic tenahuatilli',
        notFound: 'Ahmo monextiā in tlamachiliztli',
        backToSearch: 'Xicmocuepa tlatemoliztli',
        showToc: 'Tlatecpantli',
        hideToc: 'Xictlātia tlatecpantli',
        articlesDegraded: 'Tlanahuatilli ahmo moaxītia zanyēnō.',
    },
};

const NO_IDS: string[] = [];

interface LawDetailProps {
    lawId: string;
    /** The law's name and labels, when the server knows them: shown while the text loads. */
    head?: LawDetailHead;
    /**
     * The law's text, when the server read it. It is shown at once, and when
     * it is complete the browser does not ask for the articles again.
     */
    served?: ServedText;
}

export function LawDetail({ lawId, head, served }: LawDetailProps) {
    const { lang } = useLang();
    const t = content[lang];
    const [data, setData] = useState<LawDetailData | null>(null);
    const [activeArticle, setActiveArticle] = useState<string | null>(null);
    const searchInputRef = useRef<HTMLInputElement>(null);
    const [loading, setLoading] = useState(true);
    const [error, setError] = useState<string | null>(null);
    /** Seconds until the reader has requests again, when that is why the law did not load. */
    const [wait, setWait] = useState<number | null>(null);
    const [fontSize, setFontSize] = useState<FontSize>('text-base');
    const [showToc, setShowToc] = useState(false);
    const [annotationOpen, setAnnotationOpen] = useState(false);
    const [articlesDegraded, setArticlesDegraded] = useState(false);
    const articleIds = data?.articleIds ?? NO_IDS;
    const { laterPages, loadPage } = useLaterPages(lawId, articleIds);
    const cited = useMemo(() => (data ? { ...data.law, version: data.version } : undefined), [data]);
    const listed = useMemo(() => articleIds.map((id) => ({ article_id: id })), [articleIds]);

    /** Show an article, on whatever page of the law it is. */
    const showArticle = useCallback((id: string) => {
        setActiveArticle(id);
        const page = pageHolding(articleIds, id);
        if (page) void loadPage(page);
        document.getElementById(`article-${id}`)?.scrollIntoView({ behavior: 'smooth', block: 'start' });
    }, [articleIds, loadPage]);

    const goToArticle = useCallback((id: string) => {
        window.history.pushState(null, '', `#article-${id}`);
        showArticle(id);
    }, [showArticle]);

    // Back, forward, and an address edited by hand.
    useEffect(() => {
        const onHashChange = () => {
            const id = articleIdFromHash(window.location.hash);
            if (id) showArticle(id);
        };
        window.addEventListener('hashchange', onHashChange);
        return () => window.removeEventListener('hashchange', onHashChange);
    }, [showArticle]);

    /** A reference to another article of this law: the router would only look for it among those shown. */
    const followWithinLaw = (event: MouseEvent) => {
        if (event.button !== 0 || event.metaKey || event.ctrlKey || event.shiftKey || event.altKey) return;
        const link = (event.target as Element).closest<HTMLAnchorElement>('a[href]');
        if (!link || link.origin !== window.location.origin || link.pathname !== window.location.pathname) return;
        const id = articleIdFromHash(link.hash);
        if (!id || !pageHolding(articleIds, id)) return;
        event.preventDefault();
        goToArticle(id);
    };

    useEffect(() => {
        async function fetchLaw() {
            try {
                setLoading(true);

                // What the server already read is not asked for twice: the same
                // request from here would spend the reader's allowance again.
                const readFirstPage = async () => (served?.complete
                    ? { articles: served.articles, article_ids: served.articleIds, total: served.total, degraded: false }
                    : api.getLawArticles(lawId));

                // The article in the address may be on a later page. That page is
                // read before the law is shown, so the reader lands on the article.
                const target = articleIdFromHash(window.location.hash);
                const readArticles = async () => {
                    const first = await readFirstPage();
                    const page = pageHolding(first.article_ids ?? [], target);
                    if (page) await loadPage(page);
                    return first;
                };

                const [lawData, articlesData] = await Promise.all([api.getLawDetail(lawId), readArticles()]);

                const raw = (lawData.law || lawData) as Record<string, unknown>;
                const law: Law = {
                    official_id: (raw.official_id ?? raw.id ?? lawId) as string,
                    name: (raw.name ?? '') as string,
                    category: (raw.category ?? '') as string,
                    tier: (raw.tier ?? '') as string,
                    state: (raw.state as string | null) ?? null,
                    status: raw.status as string | undefined,
                    last_verified: raw.last_verified as string | null | undefined,
                    law_type: raw.law_type as string | undefined,
                    source_url: raw.source_url as string | null | undefined,
                };
                const allVersions = (lawData.versions ?? []) as LawVersion[];
                if (articlesData.degraded) {
                    setArticlesDegraded(true);
                }
                setData({
                    law,
                    version: (lawData.version as LawVersion | undefined) || allVersions[0] || ({} as LawVersion),
                    versions: allVersions,
                    articles: articlesData.articles ?? [],
                    articleIds: articlesData.article_ids ?? (articlesData.articles ?? []).map((a) => a.article_id),
                    total: articlesData.total ?? 0,
                });

                recordLawView({ id: law.official_id || lawId, name: law.name, tier: law.tier });

                if (target) setActiveArticle(target);
            } catch (err) {
                console.error('Failed to fetch law:', err);
                setWait(waitAfter(err));
                setError(err instanceof Error ? err.message : t.unknownError);
            } finally {
                setLoading(false);
            }
        }

        fetchLaw();
    // eslint-disable-next-line react-hooks/exhaustive-deps
    }, [lawId]);

    const servedText = served && served.articles.length > 0 ? <ServedLawText served={served} /> : undefined;

    if (loading) {
        return <LawDetailSkeleton head={head} text={servedText} />;
    }

    // The reader's tools could not load, but the law's text is here: it stays.
    if ((error || !data) && servedText) {
        return (
            <>
                <FailureNotice
                    message={wait === null ? null : limitMessage(wait, lang)}
                    className="container mx-auto px-4 pt-4 text-muted-foreground sm:px-6"
                />
                <LawDetailSkeleton head={head} text={servedText} pending={false} />
            </>
        );
    }

    if (error || !data) {
        return (
            <div className="container mx-auto px-4 sm:px-6 py-12 flex flex-col items-center justify-center text-center">
                <h1 className="text-xl sm:text-2xl font-bold mb-2">{t.errorTitle}</h1>
                {wait === null ? (
                    <p className="text-sm sm:text-base text-muted-foreground mb-6">{error || t.notFound}</p>
                ) : (
                    <FailureNotice message={limitMessage(wait, lang)} className="mb-6 text-muted-foreground sm:text-base" />
                )}
                <a
                    href="/busqueda"
                    className="px-4 py-2 text-sm bg-primary text-primary-foreground rounded-md hover:bg-primary/90 transition-colors"
                >
                    {t.backToSearch}
                </a>
            </div>
        );
    }

    return (
        <div className="min-h-screen bg-background flex flex-col">
            <LawHeader law={data.law} version={data.version} onlyVersion={data.versions.length === 1} />

            <div className="container mx-auto flex flex-col lg:flex-row gap-4 sm:gap-6 lg:gap-8 px-4 sm:px-6 py-6 sm:py-8 flex-1">
                {/* Left sidebar: TOC */}
                <aside className="lg:w-80 flex-shrink-0">
                    {/* Mobile TOC toggle */}
                    <button
                        onClick={() => setShowToc(!showToc)}
                        className="lg:hidden flex items-center gap-2 w-full rounded-lg border bg-card px-4 py-3 text-sm font-medium text-foreground shadow-sm mb-3"
                        aria-expanded={showToc}
                        aria-controls="toc-panel"
                    >
                        <List className="h-4 w-4" />
                        {showToc ? t.hideToc : t.showToc}
                    </button>
                    <div
                        id="toc-panel"
                        className={`${showToc ? 'block' : 'hidden'} lg:block bg-card border rounded-lg p-3 sm:p-4 shadow-sm lg:sticky lg:top-24 lg:h-fit lg:max-h-[calc(100vh-8rem)]`}
                    >
                        {/* A height of its own: a share of the panel's, which has none, let the list run past it unscrolled. */}
                        <div className="flex flex-col max-h-[40vh] lg:max-h-[calc(100vh-10rem)]">
                            <TableOfContents
                                articles={listed}
                                activeArticle={activeArticle}
                                onArticleClick={(id) => {
                                    if (window.innerWidth < 1024) setShowToc(false);
                                    goToArticle(id);
                                }}
                            />
                        </div>
                    </div>
                </aside>

                {/* Main content: Articles */}
                <main className="flex-1 min-w-0" onClickCapture={followWithinLaw}>
                    <div className="flex items-center justify-between mb-4 flex-wrap gap-2">
                        <Breadcrumbs lawName={data.law.name} />
                        <div className="flex items-center gap-2">
                            <AlertButton lawId={lawId} />
                            <button
                                onClick={() => setAnnotationOpen(true)}
                                className="inline-flex items-center gap-1.5 px-3 py-1.5 text-sm rounded-md bg-muted text-muted-foreground hover:bg-primary/10 hover:text-primary transition-colors"
                            >
                                <MessageSquare className="h-4 w-4" />
                            </button>
                            <FontSizeControl onChange={setFontSize} />
                        </div>
                    </div>
                    {articlesDegraded && (
                        <div className="mb-4 rounded-lg bg-destructive/10 px-4 py-3 text-sm text-destructive flex items-center justify-between">
                            <span>{t.articlesDegraded}</span>
                            <button
                                onClick={() => setArticlesDegraded(false)}
                                className="ml-2 p-0.5 rounded hover:bg-destructive/20 transition-colors"
                                aria-label={lang === 'es' ? 'Cerrar' : lang === 'en' ? 'Dismiss' : 'Xictlātia'}
                            >
                                <X className="h-4 w-4" />
                            </button>
                        </div>
                    )}
                    <div className="mb-4">
                        <ArticleSearch
                            lawId={lawId}
                            onResultClick={goToArticle}
                        />
                    </div>
                    <div className={fontSize}>
                        <ArticleViewer
                            articles={data.articles}
                            laterPages={laterPages}
                            onShowPage={loadPage}
                            activeArticle={activeArticle}
                            lawId={lawId}
                            lawName={data.law.name}
                            cited={cited}
                        />
                    </div>
                    <KeyboardShortcuts
                        articles={listed}
                        activeArticle={activeArticle}
                        onArticleChange={goToArticle}
                        onFocusSearch={() => searchInputRef.current?.focus()}
                        lawId={lawId}
                    />
                    <CrossReferencePanel lawId={lawId} />
                    <LawGraphContainer lawId={lawId} />
                    <VersionTimeline versions={data.versions} repealed={data.law.status === 'abrogada'} />
                    <RelatedLaws lawId={lawId} />
                    <ConversionBanner />
                </main>
            </div>

            <AnnotationPanel
                lawId={lawId}
                open={annotationOpen}
                onClose={() => setAnnotationOpen(false)}
            />
        </div>
    );
}
