/**
 * Zod schemas for runtime validation of API responses.
 *
 * Each schema mirrors the corresponding TypeScript interface in types.ts.
 * Use `safeParseResponse` to validate API data at the boundary.
 */
import { z } from "zod";

// ── Law domain ──────────────────────────────────────────────────────────

export const LawVersionSchema = z.object({
    publication_date: z.string().nullable(),
    valid_from: z.string().nullable(),
    valid_to: z.string().nullable().optional(),
    dof_url: z.string().nullable(),
    xml_file: z.string().nullable(),
    change_summary: z.string().nullable().optional(),
});

export const LawSchema = z.object({
    id: z.string(),
    name: z.string(),
    short_name: z.string().optional(),
    fullName: z.string().optional(),
    category: z.string().optional(),
    tier: z.string().optional(),
    law_type: z.enum(["legislative", "non_legislative"]).optional(),
    state: z.string().optional(),
    status: z.string().optional(),
    last_verified: z.string().optional(),
    source_url: z.string().optional(),
    versions: z.array(LawVersionSchema).optional(),
    articles: z.number().optional(),
    transitorios: z.number().optional(),
    grade: z.enum(["A", "B", "C", "D", "F"]).optional(),
    score: z.number().optional(),
    priority: z.number().optional(),
    file: z.string().optional(),
    degraded: z.boolean().optional(),
});

export const LawListItemSchema = z.object({
    id: z.string(),
    name: z.string(),
    versions: z.number(),
});

// ── Articles ────────────────────────────────────────────────────────────

export const LawArticleSchema = z.object({
    article_id: z.string(),
    text: z.string(),
});

export const LawArticleResponseSchema = z.object({
    law_id: z.string(),
    law_name: z.string(),
    total: z.number(),
    articles: z.array(LawArticleSchema),
    article_ids: z.array(z.string()).optional(),
    degraded: z.boolean().optional(),
});

// ── Search ──────────────────────────────────────────────────────────────

export const SearchResultSchema = z.object({
    id: z.string(),
    law_id: z.string(),
    law_name: z.string(),
    article: z.string(),
    snippet: z.string(),
    score: z.number(),
    date: z.string().nullish(),
    tier: z.string().optional().nullable(),
    law_type: z.string().optional().nullable(),
    status: z.string().optional().nullable(),
    municipality: z.string().optional(),
});

export const FacetBucketSchema = z.object({
    key: z.string(),
    count: z.number(),
});

export const SearchResponseSchema = z.object({
    results: z.array(SearchResultSchema),
    total: z.number().optional(),
    page: z.number().optional(),
    page_size: z.number().optional(),
    max_page_size: z.number().optional(),
    total_pages: z.number().optional(),
    warning: z.string().optional(),
    facets: z.record(z.string(), z.array(FacetBucketSchema)).optional(),
});

// ── Dashboard ───────────────────────────────────────────────────────────

export const RecentLawSchema = z.object({
    id: z.string(),
    name: z.string(),
    date: z.string(),
    tier: z.string(),
    category: z.string(),
});

export const CoverageItemSchema = z.object({
    label: z.string().optional(),
    count: z.number(),
    universe: z.number().nullable(),
    percentage: z.number().nullable(),
    description: z.string().optional(),
    source: z.string().optional(),
    last_verified: z.string().optional(),
    permanent_gaps: z.number().optional(),
    cities_covered: z.number().optional(),
    total_municipalities: z.number().optional(),
});

export const CoverageBreakdownSchema = z.object({
    leyes_vigentes: CoverageItemSchema,
    federal: CoverageItemSchema,
    state: CoverageItemSchema,
    state_all_powers: CoverageItemSchema,
    municipal: CoverageItemSchema,
});

export const DashboardStatsSchema = z.object({
    total_laws: z.number(),
    federal_count: z.number(),
    state_count: z.number(),
    municipal_count: z.number(),
    legislative_count: z.number(),
    non_legislative_count: z.number(),
    total_articles: z.number(),
    with_text: z.object({ federal: z.number(), state: z.number(), municipal: z.number() }).nullish(),
    federal_coverage: z.number(),
    state_coverage: z.number(),
    municipal_coverage: z.number(),
    total_coverage: z.number(),
    last_update: z.string().nullable(),
    recent_laws: z.array(RecentLawSchema),
    coverage: CoverageBreakdownSchema.optional(),
});

// ── Error ───────────────────────────────────────────────────────────────

export const APIErrorSchema = z.object({
    error: z.string(),
    details: z.string().optional(),
});

// ── Ingestion ───────────────────────────────────────────────────────────

export const IngestionResultsSchema = z.object({
    success_count: z.number(),
    total_laws: z.number(),
    duration_seconds: z.number().optional(),
});

export const IngestionStatusSchema = z.object({
    status: z.enum(["idle", "running", "completed", "failed", "error"]),
    message: z.string(),
    timestamp: z.string(),
    progress: z.number().optional(),
    params: z.record(z.string(), z.unknown()).optional(),
    results: IngestionResultsSchema.optional(),
    warning: z.string().optional(),
});

// ── Graph ──────────────────────────────────────────────────────────────

export const GraphNodeSchema = z.object({
    id: z.string(),
    label: z.string(),
    tier: z.string().nullable(),
    category: z.string().nullable(),
    status: z.string().nullable(),
    law_type: z.string().nullable(),
    state: z.string().nullable(),
    ref_count: z.number(),
    is_focal: z.boolean(),
});

export const GraphEdgeSchema = z.object({
    id: z.string(),
    source: z.string(),
    target: z.string(),
    weight: z.number(),
    avg_confidence: z.number(),
});

export const GraphMetaSchema = z.object({
    total_nodes: z.number(),
    total_edges: z.number(),
    depth_reached: z.number(),
    truncated: z.boolean(),
});

export const LawGraphResponseSchema = z.object({
    focal_law: z.string().nullable(),
    nodes: z.array(GraphNodeSchema),
    edges: z.array(GraphEdgeSchema),
    meta: GraphMetaSchema,
});

// ── Utility ─────────────────────────────────────────────────────────────

/**
 * Validate an API response against a Zod schema.
 * Returns the parsed data on success, or throws with a descriptive message.
 */
export function parseResponse<T>(schema: z.ZodType<T>, data: unknown): T {
    return schema.parse(data);
}

/**
 * Safely validate an API response without throwing.
 * Returns `{ success: true, data }` or `{ success: false, error }`.
 */
export function safeParseResponse<T>(
    schema: z.ZodType<T>,
    data: unknown,
): { success: true; data: T } | { success: false; error: z.ZodError } {
    const result = schema.safeParse(data);
    if (result.success) {
        return { success: true, data: result.data };
    }
    return { success: false, error: result.error };
}
