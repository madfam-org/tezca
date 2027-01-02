'use client';

import { useState, useEffect, useMemo, useRef } from 'react';
import DOMPurify from 'dompurify';
import { Search as SearchIcon, Loader2, Filter as FilterIcon, Link2, Check } from 'lucide-react';
import { SearchResultsSkeleton } from '@/components/skeletons/SearchResultsSkeleton';
import { useSearchParams } from 'next/navigation';
import Link from 'next/link';
import { Button, Card, CardContent, Badge } from "@tezca/ui";
import { SearchFilters, type SearchFilterState } from '@/components/SearchFilters';
import { SearchAutocomplete } from '@/components/SearchAutocomplete';
import { SearchLimitNotice } from '@/components/SearchLimitNotice';
import { LawStatusBadge } from '@/components/laws/LawStatusBadge';
import { Pagination } from '@/components/Pagination';
import { api, APIError } from '@/lib/api';
import { trackEvent } from '@/lib/analytics/posthog';
import { formatCalendarDate } from '@/lib/calendar-date';
import { useLang } from '@/components/providers/LanguageContext';
import { useAuth } from '@/components/providers/AuthContext';
import { TierGate } from '@/components/TierGate';
import { InterestGate } from '@/components/InterestGate';
import { MONETIZATION_ENABLED } from '@/lib/config';
import type { SearchResult, FacetBucket } from "@tezca/lib";

const content = {
    es: {
        searchError: 'Error al buscar',
        pageTitle: 'Buscar Leyes',
        searchPlaceholder: 'Buscar por artículo, título, contenido...',
        searchButton: 'Buscar',
        hideFilters: 'Ocultar Filtros',
        showFilters: 'Mostrar Filtros',
        results: 'resultados',
        noResultsFor: 'No se encontraron resultados para',
        tryDifferent: 'Intenta con otros términos de búsqueda o ajusta los filtros',
        suggestions: 'Sugerencias:',
        enterSearchTerm: 'Ingresa un término de búsqueda para comenzar',
        showing: 'Mostrando',
        of: 'de',
        result: 'resultado',
        resultPlural: 'resultados',
        page: 'Página',
        pageOf: 'de',
        published: 'Publicación:',
        relevance: 'Relevancia',
        dateLocale: 'es-MX' as const,
        shareSearch: 'Compartir búsqueda',
        copied: '¡Copiado!',
        removeFilter: 'Quitar filtro:',
        nonLegislative: 'No Legislativa',
        suggestionTerms: ['constitucion', 'codigo penal', 'trabajo', 'amparo'],
    },
    en: {
        searchError: 'Search error',
        pageTitle: 'Search Laws',
        searchPlaceholder: 'Search by article, title, content...',
        searchButton: 'Search',
        hideFilters: 'Hide Filters',
        showFilters: 'Show Filters',
        results: 'results',
        noResultsFor: 'No results found for',
        tryDifferent: 'Try different search terms or adjust filters',
        suggestions: 'Suggestions:',
        enterSearchTerm: 'Enter a search term to get started',
        showing: 'Showing',
        of: 'of',
        result: 'result',
        resultPlural: 'results',
        page: 'Page',
        pageOf: 'of',
        published: 'Published:',
        relevance: 'Relevance',
        dateLocale: 'en-US' as const,
        shareSearch: 'Share search',
        copied: 'Copied!',
        removeFilter: 'Remove filter:',
        nonLegislative: 'Non-Legislative',
        suggestionTerms: ['constitution', 'penal code', 'labor', 'amparo'],
    },
    nah: {
        searchError: 'Tlatemoliztli tlahtlac\u014Dlli',
        pageTitle: 'Tlatemoliztli Tenahuatilli',
        searchPlaceholder: 'Xict\u0113moa ic tlanahuatilli, t\u014Dc\u0101itl, tlamachiliztli...',
        searchButton: 'Tlatemoliztli',
        hideFilters: 'Xictl\u0101tia Tlapepenilistli',
        showFilters: 'Xicnextia Tlapepenilistli',
        results: 'tlanext\u012Bliztli',
        noResultsFor: 'Ahmo oncah tlanext\u012Bliztli ic',
        tryDifferent: 'Xicy\u0113yec\u014Dlti occ\u0113 tlatemoliztli ahno\u0304zo xicpátia tlapepenilistli',
        suggestions: 'Tlan\u014Dn\u014Dtzaliztli:',
        enterSearchTerm: 'Xictl\u0101lia c\u0113 tlatemoliztli ic motlaht\u014Dltia',
        showing: 'Monextia',
        of: 'ic',
        result: 'tlanext\u012Bliztli',
        resultPlural: 'tlanext\u012Bliztli',
        page: '\u0100moxihuitl',
        pageOf: 'ic',
        published: 'T\u014Dnalli:',
        relevance: 'Tlan\u0101huatilli',
        dateLocale: 'es-MX' as const,
        shareSearch: 'Xict\u0113maca tlatemoliztli',
        copied: '\u014Cmot\u0113cac!',
        removeFilter: 'Xicpohua:',
        nonLegislative: 'Ahmo Tenahuatilmachiyōtl',
        suggestionTerms: ['constitucion', 'codigo penal', 'trabajo', 'amparo'],
    },
};

const DEFAULT_FILTERS: SearchFilterState = {
    jurisdiction: ['federal'],
    category: null,
    state: null,
    municipality: null,
    status: 'all',
    law_type: 'all',
    sort: 'relevance',
    title: '',
    chapter: '',
};

const PAGE_SIZE = 10;

/** The search that an address asks for. */
function readSearchUrl(params: URLSearchParams) {
    return {
        query: params.get('q') || '',
        filters: {
            ...DEFAULT_FILTERS,
            // Present and empty means that no level is chosen, so all are searched.
            jurisdiction: params.get('jurisdiction')?.split(',').filter(Boolean) ?? DEFAULT_FILTERS.jurisdiction,
            category: params.get('category') || DEFAULT_FILTERS.category,
            state: params.get('state') || DEFAULT_FILTERS.state,
            municipality: params.get('municipality') || DEFAULT_FILTERS.municipality,
            status: params.get('status') || DEFAULT_FILTERS.status,
            law_type: params.get('law_type') || DEFAULT_FILTERS.law_type,
            sort: params.get('sort') || DEFAULT_FILTERS.sort,
            date_range: params.get('date_range') || DEFAULT_FILTERS.date_range,
            title: params.get('title') || DEFAULT_FILTERS.title,
            chapter: params.get('chapter') || DEFAULT_FILTERS.chapter,
        } satisfies SearchFilterState,
        page: Math.max(1, parseInt(params.get('page') || '1', 10) || 1),
    };
}

function buildSearchParams(q: string, f: SearchFilterState, page: number) {
    const params = new URLSearchParams();
    if (q) params.set('q', q);
    params.set('jurisdiction', f.jurisdiction.join(','));
    if (f.category) params.set('category', f.category);
    if (f.state) params.set('state', f.state);
    if (f.municipality) params.set('municipality', f.municipality);
    if (f.status !== 'all') params.set('status', f.status);
    if (f.law_type && f.law_type !== 'all') params.set('law_type', f.law_type);
    if (f.sort !== 'relevance') params.set('sort', f.sort);
    if (f.date_range) params.set('date_range', f.date_range);
    if (f.title) params.set('title', f.title);
    if (f.chapter) params.set('chapter', f.chapter);
    if (page > 1) params.set('page', String(page));
    return params;
}

/** How the last search ended. Only «done» says anything about the law. */
type Outcome = 'none' | 'done' | 'limited' | 'failed';

import { Suspense } from 'react';

function SearchContent() {
    // The address is the one record of what is searched: a search, a filter, a page
    // and the browser's back button all change it, and each change searches once.
    const address = useSearchParams()?.toString() ?? '';
    const { query, filters, page: currentPage } = useMemo(
        () => readSearchUrl(new URLSearchParams(address)),
        [address],
    );
    const typed = useRef<string | null>(null);
    const lastRequest = useRef(0);
    const [showFilters, setShowFilters] = useState(false);
    const { lang } = useLang();
    const t = content[lang];
    const { effectiveTier: tier } = useAuth();

    const [results, setResults] = useState<SearchResult[]>([]);
    const [total, setTotal] = useState(0);
    const [totalPages, setTotalPages] = useState(0);
    const [loading, setLoading] = useState(Boolean(query));
    const [outcome, setOutcome] = useState<Outcome>('none');
    const [warning, setWarning] = useState<string | null>(null);
    const [shareCopied, setShareCopied] = useState(false);
    const [facets, setFacets] = useState<Record<string, FacetBucket[]> | undefined>(undefined);
    const [maxPageSize, setMaxPageSize] = useState<number | null>(null);
    const [rateLimitRetry, setRateLimitRetry] = useState<number | null>(null);

    const searched = !loading && outcome === 'done';

    const performSearch = async () => {
        const request = ++lastRequest.current;
        const isLatest = () => request === lastRequest.current;

        setResults([]);
        setTotal(0);
        setTotalPages(0);
        setOutcome('none');
        setWarning(null);
        setRateLimitRetry(null);
        if (!query.trim()) {
            setLoading(false);
            return;
        }
        setLoading(true);

        try {
            const data = await api.search(query, { ...filters, page: currentPage, page_size: PAGE_SIZE });
            if (!isLatest()) return;

            const count = data.total || data.results.length;
            const pages = data.total_pages || Math.ceil(count / PAGE_SIZE);
            if (count > 0 && currentPage > pages) {
                // There are results, only not on a page this far.
                window.history.replaceState(null, '', `/busqueda?${buildSearchParams(query, filters, pages)}`);
                return;
            }

            setResults(data.results);
            setTotal(count);
            setTotalPages(pages);
            setFacets(data.facets);
            if (data.max_page_size != null) setMaxPageSize(data.max_page_size);
            if (data.warning) setWarning(data.warning);
            setOutcome('done');
        } catch (err) {
            if (!isLatest()) return;
            if (err instanceof APIError && err.status === 429) {
                setRateLimitRetry(err.retryAfter ?? 300);
                setOutcome('limited');
                trackEvent('search.rate_limited', { tier, retry_after: err.retryAfter ?? 300 });
            } else {
                setOutcome('failed');
            }
        }
        setLoading(false);
    };

    useEffect(() => {
        typed.current = null;
        void performSearch();
    // eslint-disable-next-line react-hooks/exhaustive-deps -- one search for each address, and no other reason
    }, [address]);

    /** Goes to the address of a search. False when it is the one already shown. */
    const goTo = (q: string, f: SearchFilterState, page: number) => {
        const next = buildSearchParams(q, f, page).toString();
        if (next === buildSearchParams(query, filters, currentPage).toString()) return false;
        window.history.pushState(null, '', `/busqueda?${next}`);
        return true;
    };

    const handleSubmitQuery = (q: string) => {
        if (q.trim()) {
            if (!goTo(q, filters, 1)) void performSearch();
            trackEvent('search.submitted', { query: q, filters });
        }
    };

    const handleFiltersChange = (newFilters: SearchFilterState) => {
        if (goTo(query, newFilters, 1) && query.trim()) {
            trackEvent('search.filtered', { query, changed_filter: Object.keys(newFilters).find(k => newFilters[k as keyof SearchFilterState] !== filters[k as keyof SearchFilterState]) });
        }
    };

    const handlePageChange = (page: number) => {
        goTo(query, filters, page);
        trackEvent('search.paginated', { page, query });
        window.scrollTo({ top: 0, behavior: 'smooth' });
    };

    return (
        <div className="min-h-screen bg-background overflow-x-hidden">
            {/* Search Header */}
            <div className="border-b border-border bg-card">
                <div className="mx-auto max-w-6xl px-4 sm:px-6 py-6 sm:py-8">
                    <h1 className="mb-4 sm:mb-6 font-display text-2xl sm:text-3xl font-bold text-foreground">
                        {t.pageTitle}
                    </h1>
                    {/* Search Bar */}
                    <div className="flex flex-col sm:flex-row gap-3 sm:gap-2">
                        <div className="relative flex-1">
                            <SearchIcon className="absolute left-3 top-1/2 h-4 w-4 sm:h-5 sm:w-5 -translate-y-1/2 text-muted-foreground z-10" />
                            <SearchAutocomplete
                                onSearch={handleSubmitQuery}
                                onQueryChange={(q) => { typed.current = q; }}
                                placeholder={t.searchPlaceholder}
                                className="pl-10 bg-background text-sm sm:text-base"
                                defaultValue={query}
                            />
                        </div>
                        <Button disabled={loading} className="w-full sm:w-auto" onClick={() => handleSubmitQuery(typed.current ?? query)}>
                            {loading ? (
                                <Loader2 className="h-4 w-4 sm:h-5 sm:w-5 animate-spin" />
                            ) : (
                                t.searchButton
                            )}
                        </Button>
                    </div>
                </div>
            </div>

            {/* Main Content */}
            <div className="mx-auto max-w-6xl px-4 sm:px-6 py-6 sm:py-8">
                {/* Mobile Filter Toggle */}
                <div className="lg:hidden mb-4">
                    <Button
                        variant="outline"
                        className="w-full flex items-center justify-center gap-2"
                        onClick={() => setShowFilters(!showFilters)}
                        aria-expanded={showFilters}
                        aria-controls="search-filters"
                    >
                        <FilterIcon className="h-4 w-4" />
                        {showFilters ? t.hideFilters : t.showFilters}
                        {!showFilters && searched && total > 0 && (
                            <Badge variant="secondary" className="ml-auto">
                                {total} {t.results}
                            </Badge>
                        )}
                    </Button>
                </div>

                {/* Layout: Sidebar + Main */}
                <div className="flex flex-col lg:flex-row gap-6 sm:gap-8">
                    {/* Filters Sidebar */}
                    <aside id="search-filters" className={`lg:w-64 lg:flex-shrink-0 ${showFilters ? 'block' : 'hidden lg:block'}`}>
                        <SearchFilters
                            filters={filters}
                            onFiltersChange={handleFiltersChange}
                            resultCount={searched ? total : undefined}
                            facets={searched ? facets : undefined}
                        />
                    </aside>

                    {/* Results */}
                    <main className="flex-1 min-w-0" aria-live="polite" role="region">
                        {(outcome === 'failed' || warning) && (
                            <div className="mb-6 rounded-lg bg-destructive/10 p-4 text-destructive">
                                {warning ?? t.searchError}
                            </div>
                        )}

                        {loading && <SearchResultsSkeleton />}

                        {outcome === 'limited' && rateLimitRetry != null && (
                            <SearchLimitNotice seconds={rateLimitRetry} onSearch={() => void performSearch()} />
                        )}

                        {searched && results.length === 0 && (
                            <div className="py-16 text-center">
                                <p className="text-lg text-muted-foreground">
                                    {t.noResultsFor} &quot;{query}&quot;
                                </p>
                                <p className="mt-2 text-sm text-muted-foreground">
                                    {t.tryDifferent}
                                </p>

                                {/* Suggest removing active filters */}
                                {(() => {
                                    const activeFilters: { label: string; reset: () => void }[] = [];
                                    if (filters.category && filters.category !== 'all')
                                        activeFilters.push({ label: filters.category, reset: () => handleFiltersChange({ ...filters, category: null }) });
                                    if (filters.state && filters.state !== 'all')
                                        activeFilters.push({ label: filters.state, reset: () => handleFiltersChange({ ...filters, state: null }) });
                                    if (filters.status !== 'all')
                                        activeFilters.push({ label: filters.status, reset: () => handleFiltersChange({ ...filters, status: 'all' }) });
                                    if (filters.law_type && filters.law_type !== 'all')
                                        activeFilters.push({ label: filters.law_type, reset: () => handleFiltersChange({ ...filters, law_type: 'all' }) });
                                    if (filters.jurisdiction.length !== 3)
                                        activeFilters.push({ label: 'jurisdiction', reset: () => handleFiltersChange({ ...filters, jurisdiction: ['federal', 'state', 'municipal'] }) });
                                    return activeFilters.length > 0 ? (
                                        <div className="mt-4">
                                            <p className="text-xs text-muted-foreground mb-2">{t.removeFilter}</p>
                                            <div className="flex flex-wrap justify-center gap-2">
                                                {activeFilters.map((f) => (
                                                    <button
                                                        key={f.label}
                                                        onClick={f.reset}
                                                        className="inline-flex items-center rounded-full border border-destructive/30 bg-destructive/5 px-3 py-1 text-sm text-destructive hover:bg-destructive/10 transition-colors"
                                                    >
                                                        &times; {f.label}
                                                    </button>
                                                ))}
                                            </div>
                                        </div>
                                    ) : null;
                                })()}

                                <div className="mt-6">
                                    <p className="text-xs text-muted-foreground mb-3">{t.suggestions}</p>
                                    <div className="flex flex-wrap justify-center gap-2">
                                        {t.suggestionTerms.map((term) => (
                                            <button
                                                key={term}
                                                onClick={() => handleSubmitQuery(term)}
                                                className="inline-flex items-center rounded-full border border-border px-3 py-1 text-sm text-foreground hover:bg-accent hover:text-accent-foreground transition-colors"
                                            >
                                                {term}
                                            </button>
                                        ))}
                                    </div>
                                </div>
                            </div>
                        )}

                        {!query && (
                            <div className="py-16 text-center">
                                <p className="text-lg text-muted-foreground">
                                    {t.enterSearchTerm}
                                </p>
                            </div>
                        )}

                        {searched && results.length > 0 && (
                            <>
                                <div className="mb-4 sm:mb-6 flex flex-col sm:flex-row items-start sm:items-center justify-between gap-2">
                                    <div className="flex items-center gap-3">
                                        <div className="text-xs sm:text-sm text-muted-foreground">
                                            {t.showing} {(currentPage - 1) * PAGE_SIZE + 1}-
                                            {Math.min(currentPage * PAGE_SIZE, total)} {t.of} {total} {total !== 1 ? t.resultPlural : t.result}
                                        </div>
                                        <button
                                            onClick={() => {
                                                navigator.clipboard.writeText(window.location.href);
                                                setShareCopied(true);
                                                setTimeout(() => setShareCopied(false), 2000);
                                            }}
                                            className="inline-flex items-center gap-1 text-xs text-muted-foreground hover:text-foreground transition-colors"
                                            aria-label={t.shareSearch}
                                        >
                                            {shareCopied ? <Check className="h-3 w-3" /> : <Link2 className="h-3 w-3" />}
                                            <span className="hidden sm:inline">{shareCopied ? t.copied : t.shareSearch}</span>
                                        </button>
                                    </div>

                                    {totalPages > 1 && (
                                        <div className="text-xs sm:text-sm text-muted-foreground">
                                            {t.page} {currentPage} {t.pageOf} {totalPages}
                                        </div>
                                    )}
                                </div>

                                {/* Results List */}
                                <div className="space-y-4">
                                    {results.map((result, index) => (
                                        <Link
                                            href={`/leyes/${result.law_id}#article-${result.article.replace('Art. ', '')}`}
                                            key={result.id || index}
                                            className="block"
                                        >
                                            <Card className="transition-all hover:shadow-lg hover:border-primary/50 cursor-pointer">
                                                <CardContent className="p-4 sm:p-6">
                                                    <div className="flex items-start justify-between gap-4">
                                                        {/* Content */}
                                                        <div className="min-w-0 flex-1">
                                                            <div className="mb-2 flex flex-wrap items-center gap-1.5 sm:gap-2">
                                                                <Badge variant="secondary" className="max-w-full justify-start rounded-md whitespace-normal font-mono text-xs">
                                                                    {result.law_name}
                                                                </Badge>
                                                                {result.tier && (
                                                                    <Badge variant="outline" className="text-xs capitalize">
                                                                        {result.tier}
                                                                    </Badge>
                                                                )}
                                                                <LawStatusBadge status={result.status} />
                                                                {result.law_type === 'non_legislative' && (
                                                                    <Badge variant="secondary" className="text-xs bg-amber-100 text-amber-800 dark:bg-amber-900/30 dark:text-amber-400">
                                                                        {t.nonLegislative}
                                                                    </Badge>
                                                                )}
                                                                {result.municipality && (
                                                                    <Badge variant="outline" className="text-xs">
                                                                        {result.municipality}
                                                                    </Badge>
                                                                )}
                                                                {result.article && (
                                                                    <span className="text-xs sm:text-sm text-muted-foreground font-medium">
                                                                        {result.article}
                                                                    </span>
                                                                )}
                                                            </div>

                                                            {/* Hierarchy breadcrumb */}
                                                            {result.hierarchy && result.hierarchy.length > 0 && (
                                                                <div className="mb-1.5 text-xs text-muted-foreground truncate">
                                                                    {result.hierarchy.join(' \u203A ')}
                                                                </div>
                                                            )}

                                                            <div
                                                                className="text-sm text-foreground line-clamp-3 break-words"
                                                                dangerouslySetInnerHTML={{ __html: DOMPurify.sanitize(result.snippet, { ALLOWED_TAGS: ['em', 'mark', 'b', 'strong'] }) }}
                                                            />

                                                            {result.date && (
                                                                <div className="mt-3 text-xs text-muted-foreground">
                                                                    {t.published} {lang === 'nah' ? result.date.slice(0, 10) : formatCalendarDate(result.date, t.dateLocale, { year: 'numeric', month: 'long', day: 'numeric' })}
                                                                </div>
                                                            )}
                                                        </div>

                                                        {/* Score */}
                                                        {result.score && (
                                                            <div className="text-right hidden sm:block">
                                                                <div className="text-xs text-muted-foreground">{t.relevance}</div>
                                                                <div className="font-display text-lg font-bold text-primary-600">
                                                                    {result.score.toFixed(1)}
                                                                </div>
                                                            </div>
                                                        )}
                                                    </div>
                                                </CardContent>
                                            </Card>
                                        </Link>
                                    ))}
                                </div>

                                {/* Tier gate / interest gate for limited search results */}
                                {maxPageSize != null && maxPageSize < 100 && (
                                    <div className="mt-6">
                                        {MONETIZATION_ENABLED ? (
                                            <TierGate
                                                variant="card"
                                                requiredTier="academic"
                                                feature={lang === 'en'
                                                    ? `You're viewing the first ${maxPageSize} results. With Academic, explore up to 100 per page.`
                                                    : lang === 'nah'
                                                    ? `Ticmotta in achtopa ${maxPageSize} tlanextīliztli. Ica Academic, xictlapo 100 ipan cē āmoxihuitl.`
                                                    : `Estás viendo los primeros ${maxPageSize} resultados. Con Academic, explora hasta 100 por página.`}
                                                benefits={lang === 'en'
                                                    ? ['100 results per page', 'LaTeX export', 'Search analytics']
                                                    : lang === 'nah'
                                                    ? ['100 tlanextīliztli', 'LaTeX tēmōhuiliztli', 'Tlanextīliztli tlaixmatiliztli']
                                                    : ['100 resultados por página', 'Exportar LaTeX', 'Análisis de búsqueda']}
                                            />
                                        ) : (
                                            <InterestGate
                                                variant="card"
                                                featureKey="advanced_search"
                                                sourcePage="search"
                                                benefits={lang === 'en'
                                                    ? ['100 results per page', 'LaTeX export', 'Search analytics']
                                                    : lang === 'nah'
                                                    ? ['100 tlanextīliztli', 'LaTeX tēmōhuiliztli', 'Tlanextīliztli tlaixmatiliztli']
                                                    : ['100 resultados por página', 'Exportar LaTeX', 'Análisis de búsqueda']}
                                            />
                                        )}
                                    </div>
                                )}

                                {/* Pagination */}
                                {totalPages > 1 && (
                                    <Pagination
                                        currentPage={currentPage}
                                        totalPages={totalPages}
                                        onPageChange={handlePageChange}
                                        className="mt-8"
                                    />
                                )}
                            </>
                        )}
                    </main>
                </div>
            </div>

            {/* Rate limit toast */}
            {rateLimitRetry != null && (
                <TierGate
                    variant="toast"
                    requiredTier={tier === 'anon' ? 'community' : 'academic'}
                    showCountdown
                    retryAfterSeconds={rateLimitRetry}
                />
            )}
        </div>
    );
}

export default function SearchPage() {
    return (
        <Suspense fallback={<div className="flex items-center justify-center min-h-screen"><Loader2 className="h-8 w-8 animate-spin" /></div>}>
            <SearchContent />
        </Suspense>
    );
}
