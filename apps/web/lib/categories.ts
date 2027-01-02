/**
 * The seven legal areas that have a page, and the names the API files their laws
 * under. Its names are in English («labor»), so `?category=laboral` found nothing.
 *
 * Used by `middleware.ts`: no Node module may be imported here.
 */
const API_NAMES = {
  civil: ['civil'],
  penal: ['penal', 'criminal'],
  mercantil: ['mercantil', 'commercial'],
  fiscal: ['fiscal'],
  laboral: ['laboral', 'labor'],
  administrativo: ['administrativo', 'administrative'],
  constitucional: ['constitucional', 'constitutional'],
} as const;

export type CategorySlug = keyof typeof API_NAMES;

export const CATEGORY_SLUGS = Object.keys(API_NAMES) as CategorySlug[];

export function isCategorySlug(value: string): value is CategorySlug {
  return Object.hasOwn(API_NAMES, value);
}

/** The API's names for the category an address names. */
export function apiCategoryNames(slug: string): readonly string[] {
  return isCategorySlug(slug) ? API_NAMES[slug] : [slug];
}

const LIST_TTL_MS = 60 * 60 * 1000;
const RETRY_MS = 60_000;
const TIMEOUT_MS = 3_000;

let list: { names: Set<string>; at: number } | null = null;
let lastFailureAt = Number.NEGATIVE_INFINITY;

/** For tests: forget the list. */
export function resetCategoryList(): void {
  list = null;
  lastFailureAt = Number.NEGATIVE_INFINITY;
}

/**
 * Whether an address names a category: one of the seven, or one the API lists
 * («reglamento»). Null when the list could not be read, which is not a «no».
 */
export async function categoryExists(apiUrl: string, slug: string): Promise<boolean | null> {
  if (isCategorySlug(slug)) return true;

  const now = Date.now();
  if ((!list || now - list.at >= LIST_TTL_MS) && now - lastFailureAt >= RETRY_MS) {
    try {
      const res = await fetch(`${apiUrl}/categories/`, {
        cache: 'no-store',
        signal: AbortSignal.timeout(TIMEOUT_MS),
        headers: { Accept: 'application/json' },
      });
      if (!res.ok) throw new Error(`HTTP ${res.status}`);
      const rows = (await res.json()) as { category: string }[];
      if (!Array.isArray(rows) || rows.length === 0) throw new Error('empty list');
      list = { names: new Set(rows.map((row) => row.category.toLowerCase())), at: now };
    } catch {
      lastFailureAt = now;
    }
  }
  return list ? list.names.has(slug.toLowerCase()) : null;
}
