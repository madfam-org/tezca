import type { Law, LawListItem, SearchResponse, DashboardStats, LawArticleResponse, IngestionStatus, RelatedLaw, CategoryItem } from "@tezca/lib";
import {
    LawSchema,
    SearchResponseSchema,
    DashboardStatsSchema,
    LawArticleResponseSchema,
    IngestionStatusSchema,
    safeParseResponse,
} from "@tezca/lib";
import { z } from "zod";

interface LawStructureNode {
    label: string;
    children: LawStructureNode[];
}

interface PaginatedResponse<T> {
    count: number;
    next: string | null;
    previous: string | null;
    results: T[];
}

interface AdminMetricsResponse {
    total_laws: number;
    counts: { federal: number; state: number };
    top_categories: { category: string; count: number }[];
    quality_distribution: Record<string, number> | null;
    last_updated: string;
}

export interface AnnotationData {
    id: number;
    law_id: string;
    article_id: string;
    text: string;
    highlight_start: number | null;
    highlight_end: number | null;
    color: string;
    created_at: string;
    updated_at: string;
}

export interface NotificationData {
    id: number;
    title: string;
    title_en: string;
    body: string;
    link: string;
    is_read: boolean;
    created_at: string;
}

/** A favourite law kept in the account. Without a name when the law is no longer here. */
export interface AccountBookmark {
    id: string;
    name: string | null;
    bookmarkedAt: string | null;
}

export interface AlertData {
    id: number;
    law_id: string;
    category: string;
    state: string;
    alert_type: string;
    delivery: string;
    created_at: string;
}

export interface ApiKeyData {
    prefix: string;
    name: string;
    tier: string;
    scopes: string[];
    is_active: boolean;
    created_at: string;
    last_used_at: string | null;
}

import { API_BASE_URL } from './config';
import { ARTICLES_PER_PAGE } from './law-pages';

class APIError extends Error {
    constructor(public status: number, message: string, public retryAfter?: number) {
        super(message);
        this.name = 'APIError';
    }
}

/**
 * Fetch data from the API and optionally validate against a Zod schema.
 * In development, validation errors are logged as warnings.
 * The raw data is always returned to avoid breaking the UI.
 */
async function fetcher<T>(endpoint: string, options?: RequestInit, schema?: z.ZodType<T>): Promise<T> {
    const url = `${API_BASE_URL}${endpoint}`;

    try {
        const response = await fetch(url, {
            ...options,
            headers: {
                'Content-Type': 'application/json',
                ...options?.headers,
            },
        });

        if (!response.ok) {
            if (response.status === 429) {
                const body = await response.json().catch(() => ({}));
                const wait = body.retry_after ?? Number(response.headers?.get('Retry-After'));
                throw new APIError(429, 'rate_limited', wait || 300);
            }
            throw new APIError(
                response.status,
                `API request failed: ${response.statusText}`
            );
        }

        const data = await response.json();

        if (schema && process.env.NODE_ENV === 'development') {
            const result = safeParseResponse(schema, data);
            if (!result.success) {
                console.warn(
                    `[API] Validation warning for ${endpoint}:`,
                    result.error.issues,
                );
            }
        }

        return data as T;
    } catch (error) {
        if (error instanceof APIError) {
            throw error;
        }
        throw new APIError(500, `Network error: ${(error as Error).message}`);
    }
}

export const api = {
    /**
     * Get paginated laws with optional filters
     */
    getLaws: async (options?: {
        page?: number;
        page_size?: number;
        tier?: string;
        state?: string;
        category?: string;
        status?: string;
        law_type?: string;
        sort?: string;
        q?: string;
    }): Promise<PaginatedResponse<LawListItem>> => {
        const params = new URLSearchParams();
        if (options?.page) params.set('page', options.page.toString());
        if (options?.page_size) params.set('page_size', options.page_size.toString());
        if (options?.tier) params.set('tier', options.tier);
        if (options?.state) params.set('state', options.state);
        if (options?.category) params.set('category', options.category);
        if (options?.status) params.set('status', options.status);
        if (options?.law_type) params.set('law_type', options.law_type);
        if (options?.sort) params.set('sort', options.sort);
        if (options?.q) params.set('q', options.q);
        const qs = params.toString();
        return fetcher<PaginatedResponse<LawListItem>>(`/laws/${qs ? `?${qs}` : ''}`);
    },

    /**
     * Get a single law by ID (flat Law object)
     */
    getLaw: async (lawId: string): Promise<Law> => {
        return fetcher<Law>(`/laws/${lawId}/`, undefined, LawSchema);
    },

    /**
     * Get full law detail including versions (raw API response shape).
     *
     * The API returns a flat object with law fields at the top level plus
     * a `versions` array. LawDetail.tsx normalises this into LawDetailData.
     */
    getLawDetail: async (lawId: string): Promise<Record<string, unknown>> => {
        return fetcher(`/laws/${lawId}/`);
    },

    /**
     * Get list of states
     */
    getStates: async (options?: RequestInit): Promise<{ states: string[] }> => {
        return fetcher<{ states: string[] }>('/states/', options);
    },

    /**
     * Get global dashboard statistics
     */
    getStats: async (): Promise<DashboardStats> => {
        return fetcher<DashboardStats>('/stats/', undefined, DashboardStatsSchema);
    },

    /**
     * Search laws and articles
     */
    search: async (
        query: string,
        options?: {
            jurisdiction?: string[];
            category?: string | null;
            state?: string | null;
            municipality?: string | null;
            status?: string;
            law_type?: string;
            sort?: string;
            date_range?: string;
            title?: string;
            chapter?: string;
            page?: number;
            page_size?: number;
        }
    ): Promise<SearchResponse> => {
        const params = new URLSearchParams({ q: query });

        // Add optional filters
        if (options?.jurisdiction && options.jurisdiction.length > 0) {
            params.append('jurisdiction', options.jurisdiction.join(','));
        }
        if (options?.category && options.category !== 'all') {
            params.append('category', options.category);
        }
        if (options?.state && options.state !== 'all') {
            params.append('state', options.state);
        }
        if (options?.municipality && options.municipality !== 'all') {
            params.append('municipality', options.municipality);
        }
        if (options?.status && options.status !== 'all') {
            params.append('status', options.status);
        }
        if (options?.law_type && options.law_type !== 'all') {
            params.append('law_type', options.law_type);
        }
        if (options?.sort && options.sort !== 'relevance') {
            params.append('sort', options.sort);
        }
        if (options?.date_range && options.date_range !== 'all') {
            params.append('date_range', options.date_range);
        }
        if (options?.page) {
            params.append('page', options.page.toString());
        }
        if (options?.page_size) {
            params.append('page_size', options.page_size.toString());
        }

        // Structural filters
        if (options?.title) {
            params.append('title', options.title);
        }
        if (options?.chapter) {
            params.append('chapter', options.chapter);
        }

        return fetcher<SearchResponse>(`/search/?${params}`, undefined, SearchResponseSchema);
    },
    /**
     * Get the text (articles) of a law, one page at a time. The first page is
     * asked for with no parameters, as the server asks for it (`lib/law-text.ts`).
     */
    getLawArticles: async (lawId: string, page = 1): Promise<LawArticleResponse> => {
        const query = page > 1 ? `?page=${page}&page_size=${ARTICLES_PER_PAGE}` : '';
        return fetcher<LawArticleResponse>(`/laws/${lawId}/articles/${query}`, undefined, LawArticleResponseSchema);
    },

    /**
     * Get structure (books, titles, chapters) for a law
     */
    getLawStructure: async (lawId: string): Promise<{ law_id: string; structure: LawStructureNode[] }> => {
        return fetcher<{ law_id: string; structure: LawStructureNode[] }>(`/laws/${lawId}/structure/`);
    },

    /**
     * Get municipalities with law counts
     */
    getMunicipalities: async (state?: string): Promise<{ municipality: string; state: string; count: number }[]> => {
        const params = state ? `?state=${encodeURIComponent(state)}` : '';
        const res = await fetch(`${API_BASE_URL}/municipalities/${params}`);
        if (!res.ok) return [];
        return res.json();
    },

    /**
     * Full-text search within a specific law's articles (ES-powered)
     */
    searchWithinLaw: async (lawId: string, q: string): Promise<{ total: number; results: { article_id: string; snippet: string; score: number }[] }> => {
        if (!q.trim()) return { total: 0, results: [] };
        return fetcher(`/laws/${lawId}/search/?q=${encodeURIComponent(q)}`);
    },

    /**
     * Law-name autocomplete suggestions
     */
    suggest: async (q: string): Promise<{ id: string; name: string; tier: string }[]> => {
        if (q.length < 2) return [];
        const res = await fetch(`${API_BASE_URL}/suggest/?q=${encodeURIComponent(q)}`);
        if (!res.ok) return [];
        const data = await res.json();
        return data.suggestions ?? data;
    },

    /**
     * Get related laws for a given law
     */
    getRelatedLaws: async (lawId: string): Promise<{ law_id: string; related: RelatedLaw[] }> => {
        return fetcher<{ law_id: string; related: RelatedLaw[] }>(`/laws/${lawId}/related/`);
    },

    /**
     * Get all categories with law counts
     */
    getCategories: async (): Promise<CategoryItem[]> => {
        return fetcher<CategoryItem[]>('/categories/');
    },

    /**
     * Get cross-references for multiple articles in a single request.
     *
     * Collapses N per-article API calls into one POST per chunk.
     * The batch endpoint accepts up to 200 article IDs; larger arrays
     * are automatically chunked and the results merged.
     */
    getBatchArticleReferences: async (
        lawId: string,
        articleIds: string[]
    ): Promise<Record<string, { outgoing: CrossReferenceData[]; incoming: IncomingCrossReference[] }>> => {
        if (articleIds.length === 0) return {};

        const CHUNK_SIZE = 200;
        const chunks: string[][] = [];
        for (let i = 0; i < articleIds.length; i += CHUNK_SIZE) {
            chunks.push(articleIds.slice(i, i + CHUNK_SIZE));
        }

        const results = await Promise.all(
            chunks.map(chunk =>
                fetcher<{ references: Record<string, { outgoing: CrossReferenceData[]; incoming: IncomingCrossReference[] }> }>(
                    `/laws/${lawId}/articles/references/batch/`,
                    { method: 'POST', body: JSON.stringify({ article_ids: chunk }) }
                )
            )
        );

        const merged: Record<string, { outgoing: CrossReferenceData[]; incoming: IncomingCrossReference[] }> = {};
        for (const result of results) {
            Object.assign(merged, result.references);
        }
        return merged;
    },

    /**
     * Get cross-reference statistics for a law
     */
    getLawReferences: async (lawId: string): Promise<{
        statistics: {
            total_outgoing: number;
            total_incoming: number;
            most_referenced_laws: { slug: string; count: number }[];
            most_citing_laws: { slug: string; count: number }[];
        };
    }> => {
        return fetcher(`/laws/${lawId}/references/`);
    },

    /**
     * Admin Dashboard endpoints
     */
    getAdminMetrics: async () => {
        return fetcher<AdminMetricsResponse>('/admin/metrics/');
    },

    getJobStatus: async () => {
        return fetcher<IngestionStatus>('/admin/jobs/status/', undefined, IngestionStatusSchema);
    },

    listJobs: async () => {
        return fetcher<{ jobs: IngestionStatus[] }>('/admin/jobs/');
    },

    // ── User Preferences ────────────────────────────────────────────

    getUserPreferences: async (token: string) => {
        return fetcher<{
            bookmarks: string[];
            recently_viewed: string[];
            preferences: Record<string, unknown>;
            updated_at: string;
        }>('/user/preferences/', { headers: { Authorization: `Bearer ${token}` } });
    },

    getBookmarks: async (token: string) => {
        return fetcher<{ laws: AccountBookmark[] }>('/user/bookmarks/', {
            headers: { Authorization: `Bearer ${token}` },
        });
    },

    changeBookmarks: async (
        token: string,
        change: { action: 'add' | 'remove'; law_id: string } | { action: 'join'; laws: { id: string; bookmarkedAt: string }[] },
    ) => {
        return fetcher<{ laws: AccountBookmark[] }>('/user/bookmarks/', {
            method: 'PATCH',
            headers: { Authorization: `Bearer ${token}` },
            body: JSON.stringify(change),
        });
    },

    syncRecentlyViewed: async (token: string, lawId: string) => {
        return fetcher<{ recently_viewed: string[] }>('/user/recently-viewed/', {
            method: 'PATCH',
            headers: { Authorization: `Bearer ${token}` },
            body: JSON.stringify({ law_id: lawId }),
        });
    },

    // ── Annotations ─────────────────────────────────────────────────

    getAnnotations: async (token: string, lawId?: string, page?: number) => {
        const params = new URLSearchParams();
        if (lawId) params.set('law_id', lawId);
        if (page) params.set('page', page.toString());
        const qs = params.toString();
        return fetcher<{
            total: number;
            page: number;
            annotations: AnnotationData[];
        }>(`/user/annotations/${qs ? `?${qs}` : ''}`, {
            headers: { Authorization: `Bearer ${token}` },
        });
    },

    createAnnotation: async (token: string, data: {
        law_id: string;
        article_id: string;
        text: string;
        color?: string;
        highlight_start?: number;
        highlight_end?: number;
    }) => {
        return fetcher<AnnotationData>('/user/annotations/', {
            method: 'POST',
            headers: { Authorization: `Bearer ${token}` },
            body: JSON.stringify(data),
        });
    },

    updateAnnotation: async (token: string, id: number, data: {
        text?: string;
        color?: string;
    }) => {
        return fetcher<AnnotationData>(`/user/annotations/${id}/`, {
            method: 'PUT',
            headers: { Authorization: `Bearer ${token}` },
            body: JSON.stringify(data),
        });
    },

    deleteAnnotation: async (token: string, id: number) => {
        return fetcher<void>(`/user/annotations/${id}/`, {
            method: 'DELETE',
            headers: { Authorization: `Bearer ${token}` },
        });
    },

    // ── Notifications ───────────────────────────────────────────────

    getNotifications: async (token: string, page?: number) => {
        const qs = page ? `?page=${page}` : '';
        return fetcher<{
            total: number;
            unread: number;
            page: number;
            notifications: NotificationData[];
        }>(`/user/notifications/${qs}`, {
            headers: { Authorization: `Bearer ${token}` },
        });
    },

    markNotificationsRead: async (token: string, ids?: number[]) => {
        return fetcher<{ marked_read: number }>('/user/notifications/mark-read/', {
            method: 'POST',
            headers: { Authorization: `Bearer ${token}` },
            body: JSON.stringify(ids ? { ids } : { all: true }),
        });
    },

    // ── Alerts ──────────────────────────────────────────────────────

    getAlerts: async (token: string) => {
        return fetcher<{
            alerts: AlertData[];
        }>('/user/alerts/', {
            headers: { Authorization: `Bearer ${token}` },
        });
    },

    createAlert: async (token: string, data: {
        law_id?: string;
        category?: string;
        state?: string;
        alert_type: string;
        delivery?: string;
    }) => {
        return fetcher<AlertData>('/user/alerts/', {
            method: 'POST',
            headers: { Authorization: `Bearer ${token}` },
            body: JSON.stringify(data),
        });
    },

    deleteAlert: async (token: string, id: number) => {
        return fetcher<void>(`/user/alerts/${id}/`, {
            method: 'DELETE',
            headers: { Authorization: `Bearer ${token}` },
        });
    },

    // ── User API Keys ────────────────────────────────────────────────

    getUserApiKeys: async (token: string) => {
        return fetcher<{
            keys: ApiKeyData[];
            total: number;
        }>('/user/apikeys/', {
            headers: { Authorization: `Bearer ${token}` },
        });
    },

    createUserApiKey: async (token: string, data: { name: string }) => {
        return fetcher<ApiKeyData & { key: string }>('/user/apikeys/', {
            method: 'POST',
            headers: { Authorization: `Bearer ${token}` },
            body: JSON.stringify(data),
        });
    },

    updateUserApiKey: async (token: string, prefix: string, data: { name: string }) => {
        return fetcher<ApiKeyData>(`/user/apikeys/${prefix}/`, {
            method: 'PATCH',
            headers: { Authorization: `Bearer ${token}` },
            body: JSON.stringify(data),
        });
    },

    revokeUserApiKey: async (token: string, prefix: string) => {
        return fetcher<void>(`/user/apikeys/${prefix}/revoke/`, {
            method: 'DELETE',
            headers: { Authorization: `Bearer ${token}` },
        });
    },

    /**
     * Get public coverage statistics
     */
    getCoverage: async () => {
        return fetcher<{
            total_laws: number;
            total_items: number;
            total_universe: number;
            overall_pct: number;
            total_articles?: number | null;
            tiers: Array<{
                id: string;
                name: Record<string, string>;
                have: number;
                universe: number | null;
                pct: number | null;
                color: string;
                confidence?: string | null;
                note?: Record<string, string>;
            }>;
            coverage_views?: Record<string, {
                label: Record<string, string>;
                universe: number;
                captured: number;
                pct: number | null;
            }>;
            state_coverage?: Array<{
                state: string;
                legislative: number;
                non_legislative: number;
                total: number;
            }>;
            last_updated: string;
            version: string;
        }>('/coverage/');
    },

    searchJudicial: async (params: {
        q: string;
        tipo?: string;
        materia?: string;
        page?: number;
        page_size?: number;
    }) => {
        const searchParams = new URLSearchParams({ q: params.q });
        if (params.tipo) searchParams.set('tipo', params.tipo);
        if (params.materia) searchParams.set('materia', params.materia);
        if (params.page) searchParams.set('page', String(params.page));
        if (params.page_size) searchParams.set('page_size', String(params.page_size));
        return fetcher<{
            total: number;
            page: number;
            page_size: number;
            query: string;
            results: Array<{
                id: number;
                registro: string;
                epoca: string;
                instancia: string;
                materia: string;
                tipo: string;
                rubro: string;
                ponente: string;
                fecha_publicacion: string | null;
            }>;
        }>(`/judicial/search/?${searchParams}`);
    },

    // ── Graph ─────────────────────────────────────────────────────────

    getLawGraph: async (
        lawId: string,
        opts?: { depth?: number; min_confidence?: number; max_nodes?: number; direction?: string }
    ): Promise<GraphResponse> => {
        const params = new URLSearchParams();
        if (opts?.depth) params.set('depth', String(opts.depth));
        if (opts?.min_confidence) params.set('min_confidence', String(opts.min_confidence));
        if (opts?.max_nodes) params.set('max_nodes', String(opts.max_nodes));
        if (opts?.direction) params.set('direction', opts.direction);
        const qs = params.toString();
        return fetcher<GraphResponse>(`/laws/${lawId}/graph/${qs ? `?${qs}` : ''}`);
    },

    getGraphOverview: async (
        opts?: { tier?: string; category?: string; min_weight?: number; max_nodes?: number }
    ): Promise<GraphResponse> => {
        const params = new URLSearchParams();
        if (opts?.tier) params.set('tier', opts.tier);
        if (opts?.category) params.set('category', opts.category);
        if (opts?.min_weight) params.set('min_weight', String(opts.min_weight));
        if (opts?.max_nodes) params.set('max_nodes', String(opts.max_nodes));
        const qs = params.toString();
        return fetcher<GraphResponse>(`/graph/overview/${qs ? `?${qs}` : ''}`);
    },

    getGraphShowcase: async (): Promise<GraphResponse> => {
        return fetcher<GraphResponse>('/graph/showcase/');
    },

    getJudicialStats: async () => {
        return fetcher<{
            total: number;
            by_tipo: Record<string, number>;
            by_materia: Record<string, number>;
            by_epoca: Record<string, number>;
        }>('/judicial/stats/');
    },

};

// ── Graph types ──────────────────────────────────────────────────────

export interface GraphNode {
    id: string;
    label: string;
    tier: string | null;
    category: string | null;
    status: string | null;
    law_type: string | null;
    state: string | null;
    ref_count: number;
    is_focal: boolean;
    short_name?: string | null;
}

export interface GraphEdge {
    id: string;
    source: string;
    target: string;
    weight: number;
    avg_confidence: number;
}

export interface GraphResponse {
    focal_law: string | null;
    nodes: GraphNode[];
    edges: GraphEdge[];
    meta: {
        total_nodes: number;
        total_edges: number;
        depth_reached: number;
        truncated: boolean;
    };
}

// ── Cross-reference types ────────────────────────────────────────────

export interface CrossReferenceData {
    text: string;
    targetLawSlug: string | null;
    targetArticle: string | null;
    fraction: string | null;
    confidence: number;
    startPos: number;
    endPos: number;
    targetUrl: string | null;
}

export interface IncomingCrossReference {
    sourceLawSlug: string;
    sourceArticle: string;
    text: string;
    confidence: number;
    sourceUrl: string;
}

export { APIError };
