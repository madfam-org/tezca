/**
 * What the server needs to render a law page's head: its name, tier, category,
 * state, status and source, for every law, kept in memory.
 *
 * Why it exists. The law page (`app/leyes/[id]`) used to ask `/laws/<id>/`
 * through the public host once per page it rendered. The API limits an
 * anonymous client to 10 requests a minute and 100 an hour
 * (`TieredRateThrottle`), and the web server is one such client for every
 * visitor and crawler at once, so almost every read answered 429. The page then
 * rendered «Ley no encontrada» as its title and description, inherited the home
 * page as its canonical address, and carried no structured data (found
 * 2026-12-24). The sitemap had the same fault on 2026-11-27 and reads
 * `/law-index/` since (`lib/sitemap-laws.ts`).
 *
 * How it works:
 *
 * - `/law-heads/` (`apps/api/law_index_views.py`) returns every law in one
 *   cached response under its own per-IP limit. One request fills the
 *   inventory; it is asked for inside the cluster (`INTERNAL_API_URL`).
 * - The inventory is served from memory for `HEADS_TTL_MS`. After that it is
 *   still served while a refresh runs behind it. A failed refresh keeps the
 *   last copy.
 * - An id the inventory does not hold (a law ingested since the last refresh,
 *   or an address that names no law) is asked for once at `/laws/<id>/`. That
 *   read spends the anonymous quota, so its answer is remembered for
 *   `SINGLE_TTL_MS` and at most `SINGLE_CACHE_MAX` answers are kept.
 * - With no inventory yet (a new pod), a request waits for the first read up
 *   to `COLD_BUDGET_MS`, then asks for the one law.
 *
 * `lookupLawHead` never throws. It answers one of three things, and the caller
 * must keep them apart: `found`; `missing`, which only a 404 from the API
 * says; and `unknown`, when nothing could be established. A page must not say
 * «not found» for `unknown`.
 */

export interface LawHead {
  id: string;
  name: string;
  shortName: string | null;
  tier: string | null;
  category: string | null;
  state: string | null;
  status: string | null;
  sourceUrl: string | null;
  /** ISO 8601, when the inventory carries it. */
  updatedAt: string | null;
}

export type LawHeadLookup =
  | { kind: 'found'; law: LawHead }
  | { kind: 'missing' }
  | { kind: 'unknown' };

/** How long a complete inventory is served before a refresh starts behind it. */
export const HEADS_TTL_MS = 60 * 60 * 1000;
/** Longest a request waits for the first inventory of a new process. */
export const COLD_BUDGET_MS = 3_000;
/** After a failed refresh, the next one waits at least this long. */
export const REFRESH_RETRY_MS = 60_000;
/** How long the answer for one id outside the inventory is remembered. */
export const SINGLE_TTL_MS = 10 * 60 * 1000;
/** `unknown` is remembered briefly, so a throttled API is not asked in a loop. */
export const UNKNOWN_TTL_MS = 30_000;
export const SINGLE_CACHE_MAX = 2_000;

const INVENTORY_TIMEOUT_MS = 20_000;
const SINGLE_TIMEOUT_MS = 5_000;

type Sleepless = { fetchImpl: typeof fetch; now: () => number };

export interface LawHeadOptions {
  fetchImpl?: typeof fetch;
  now?: () => number;
}

interface Inventory {
  byId: Map<string, LawHead>;
  at: number;
}

let inventory: Inventory | null = null;
let refreshing: Promise<void> | null = null;
let lastFailureAt = Number.NEGATIVE_INFINITY;
let generation = 0;
const singles = new Map<string, { lookup: LawHeadLookup; until: number }>();

/** Test hook: forget everything and detach any refresh still running. */
export function resetLawHeads(): void {
  inventory = null;
  refreshing = null;
  lastFailureAt = Number.NEGATIVE_INFINITY;
  singles.clear();
  generation++;
}

function text(value: unknown): string | null {
  return typeof value === 'string' && value.trim() ? value : null;
}

/** A head from named values; null when it has no id or no name. */
function headFrom(record: Record<string, unknown>): LawHead | null {
  const id = text(record.id);
  if (!id) return null;
  const stamp = text(record.updated_at);
  return {
    id,
    name: text(record.name) ?? id,
    shortName: text(record.short_name),
    tier: text(record.tier),
    category: text(record.category),
    state: text(record.state),
    status: text(record.status),
    sourceUrl: text(record.source_url),
    updatedAt: stamp && Number.isFinite(Date.parse(stamp)) ? stamp : null,
  };
}

/**
 * Parse a `/law-heads/` body: `fields` names each row's columns. Null when the
 * body is not that shape or lists no law; a row with no id is skipped.
 */
export function parseLawHeads(body: unknown): Map<string, LawHead> | null {
  if (!body || typeof body !== 'object') return null;
  const { fields, laws } = body as { fields?: unknown; laws?: unknown };
  if (!Array.isArray(fields) || !fields.every((f) => typeof f === 'string')) return null;
  if (!fields.includes('id') || !fields.includes('name')) return null;
  if (!Array.isArray(laws) || laws.length === 0) return null;

  const byId = new Map<string, LawHead>();
  for (const row of laws) {
    if (!Array.isArray(row)) return null;
    const record: Record<string, unknown> = {};
    (fields as string[]).forEach((field, i) => {
      record[field] = row[i];
    });
    const head = headFrom(record);
    if (head) byId.set(head.id, head);
  }
  return byId.size > 0 ? byId : null;
}

async function refreshInventory(apiUrl: string, deps: Sleepless): Promise<void> {
  const gen = generation;
  const url = `${apiUrl}/law-heads/`;
  let reason: string;
  try {
    const res = await deps.fetchImpl(url, {
      cache: 'no-store',
      signal: AbortSignal.timeout(INVENTORY_TIMEOUT_MS),
      headers: { Accept: 'application/json' },
    });
    if (res.ok) {
      const byId = parseLawHeads(await res.json());
      if (gen !== generation) return;
      if (byId) {
        inventory = { byId, at: deps.now() };
        singles.clear();
        console.info(`[law-heads] inventory complete: ${byId.size} laws`);
        return;
      }
      reason = 'malformed or empty body';
    } else {
      reason = `HTTP ${res.status}`;
    }
  } catch (err) {
    reason = err instanceof Error ? err.message : String(err);
  }
  if (gen !== generation) return;
  lastFailureAt = deps.now();
  const kept = inventory ? `; serving the copy of ${inventory.byId.size} laws` : '; no copy held';
  console.error(`[law-heads] inventory unavailable (${url}: ${reason})${kept}`);
}

/** Start a background refresh unless one is running; never rejects. */
function startRefresh(apiUrl: string, deps: Sleepless): Promise<void> {
  if (refreshing) return refreshing;
  const run = refreshInventory(apiUrl, deps).catch((err) => {
    lastFailureAt = deps.now();
    console.error('[law-heads] inventory refresh failed', err);
  });
  refreshing = run;
  void run.finally(() => {
    if (refreshing === run) refreshing = null;
  });
  return run;
}

function settlesWithin(run: Promise<void>, ms: number): Promise<void> {
  let timer: ReturnType<typeof setTimeout> | undefined;
  const budget = new Promise<void>((resolve) => {
    timer = setTimeout(resolve, ms);
  });
  return Promise.race([run, budget]).finally(() => clearTimeout(timer));
}

function remember(id: string, lookup: LawHeadLookup, now: number): LawHeadLookup {
  if (singles.size >= SINGLE_CACHE_MAX) {
    const oldest = singles.keys().next().value;
    if (oldest !== undefined) singles.delete(oldest);
  }
  const ttl = lookup.kind === 'unknown' ? UNKNOWN_TTL_MS : SINGLE_TTL_MS;
  singles.set(id, { lookup, until: now + ttl });
  return lookup;
}

/** One law from `/laws/<id>/`: 200 is found, 404 is missing, anything else unknown. */
async function lookupSingle(apiUrl: string, id: string, deps: Sleepless): Promise<LawHeadLookup> {
  const held = singles.get(id);
  if (held && deps.now() < held.until) return held.lookup;

  let lookup: LawHeadLookup = { kind: 'unknown' };
  try {
    const res = await deps.fetchImpl(`${apiUrl}/laws/${encodeURIComponent(id)}/`, {
      cache: 'no-store',
      signal: AbortSignal.timeout(SINGLE_TIMEOUT_MS),
      headers: { Accept: 'application/json' },
    });
    if (res.ok) {
      const data = (await res.json()) as Record<string, unknown>;
      const record = (data.law && typeof data.law === 'object' ? data.law : data) as Record<string, unknown>;
      // The detail endpoint derives `state` from the id; only the inventory
      // carries the real column, so it is not taken from here.
      const head = headFrom({ ...record, id: text(record.id) ?? id, state: null });
      if (head) lookup = { kind: 'found', law: head };
    } else if (res.status === 404) {
      lookup = { kind: 'missing' };
    } else {
      console.warn(`[law-heads] /laws/${id}/ answered HTTP ${res.status}; the page renders without its head`);
    }
  } catch (err) {
    console.warn(`[law-heads] /laws/${id}/ failed: ${err instanceof Error ? err.message : String(err)}`);
  }
  return remember(id, lookup, deps.now());
}

/**
 * The head of one law. Never throws. See the file comment for the three
 * answers and for how long each read is kept.
 */
export async function lookupLawHead(
  apiUrl: string,
  id: string,
  options: LawHeadOptions = {},
): Promise<LawHeadLookup> {
  const deps: Sleepless = { fetchImpl: options.fetchImpl ?? fetch, now: options.now ?? Date.now };
  if (!id) return { kind: 'missing' };

  const fresh = inventory !== null && deps.now() - inventory.at < HEADS_TTL_MS;
  if (!fresh && deps.now() - lastFailureAt >= REFRESH_RETRY_MS) {
    const run = startRefresh(apiUrl, deps);
    if (!inventory) await settlesWithin(run, COLD_BUDGET_MS);
  }

  const law = inventory?.byId.get(id);
  if (law) return { kind: 'found', law };
  return lookupSingle(apiUrl, id, deps);
}
