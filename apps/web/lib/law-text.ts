/**
 * The text of a law, read by the server so that the page as served carries it.
 *
 * Why it exists. A law page used to carry the law's name and nothing of its
 * text until JavaScript ran: the articles were asked for by the browser. A
 * search engine indexed about a thousand characters of menus and footer for
 * each of 30,000 laws, and an assistant asked to open the Constitution read
 * its title and no article (found 2026-12-25).
 *
 * The constraint. The API limits an anonymous client to 10 requests a minute
 * and 100 an hour (`TieredRateThrottle`), counted by address. The web server
 * is one address for every visitor and crawler at once, so a read per page in
 * its own name is refused within seconds; that is how the law page's head
 * broke on 2026-12-24 (`lib/law-heads.ts`). A law's text cannot be kept for
 * every law in one inventory as its head is: it is megabytes per law.
 *
 * How it works:
 *
 * - The server asks `/laws/<id>/articles/` **on the visitor's behalf**: it
 *   passes the visitor's address in `X-Forwarded-For`, which is what the API's
 *   limit counts by, and the site's origin, as the visitor's browser does. The
 *   read then spends the visitor's allowance for the site, exactly as the same
 *   request from their browser did. It raises nobody's limit.
 * - What comes back is kept in memory for `TEXT_TTL_MS`, up to
 *   `CACHE_CHARS_MAX` characters in all, least recently used first out. A law
 *   in the cache costs no request and no allowance.
 * - Concurrent readers of one law share one request.
 * - A failed refresh serves the copy already held, however old. With no copy,
 *   the read answers `unavailable` and the page is served as before, with the
 *   law's name; the browser then asks for the text itself.
 * - At most `SERVED_CHARS_MAX` characters of a law are served in the page. A
 *   longer law is served up to that point and marked incomplete, and the
 *   browser fetches the rest as it always did.
 *
 * What it does not do: a visitor or crawler that asks for more than its
 * allowance of laws that are not in the cache gets those pages without the
 * text, as before. A service identity for the web server (the API's `internal`
 * tier) would remove that limit and needs a credential this module does not
 * have.
 *
 * `readLawText` never throws.
 */
import { isIP } from 'node:net';

export interface ServedArticle {
  article_id: string;
  text: string;
}

export interface ServedLawText {
  articles: ServedArticle[];
  /** How many articles the law has in all, as the API counts them. */
  total: number;
  /**
   * True when `articles` is everything the page's own request for the
   * articles would return, so the browser need not ask again. A law of more
   * than one page (`lib/law-pages.ts`) is served up to its first page.
   */
  complete: boolean;
  /** Every article id of the law, in order, when the law takes more than one page. */
  articleIds?: string[];
}

export type LawTextRead =
  | { kind: 'found'; text: ServedLawText }
  | { kind: 'unavailable'; reason: string };

/** The origin that the visitor's browser would name. */
const SITE_ORIGIN = new URL(process.env.NEXT_PUBLIC_SITE_URL || 'https://tezca.mx').origin;

/** How long a law's text is served from memory before it is asked for again. */
export const TEXT_TTL_MS = 60 * 60 * 1000;
/** Longest the page waits for a law's text before it is served without it. */
export const TEXT_TIMEOUT_MS = 3_500;
/** Most characters of one law's text put in a served page. */
export const SERVED_CHARS_MAX = 600_000;
/** Most characters held in memory in all. The pod has 512 MiB. */
export const CACHE_CHARS_MAX = 12_000_000;

type Deps = { fetchImpl: typeof fetch; now: () => number };
type Entry = { text: ServedLawText; chars: number; at: number };

/** Insertion order is recency: a hit is deleted and set again. */
const cache = new Map<string, Entry>();
let heldChars = 0;
const inflight = new Map<string, Promise<LawTextRead>>();

function charsOf(articles: ServedArticle[]): number {
  let chars = 0;
  for (const article of articles) chars += article.text.length + article.article_id.length;
  return chars;
}

function parseArticleIds(ids: unknown): string[] | undefined {
  if (!Array.isArray(ids) || ids.length === 0) return undefined;
  return ids.every((id) => typeof id === 'string' && id !== '') ? ids : undefined;
}

/**
 * Read an `/articles/` body into what the page serves. Null when the body is
 * not that shape. A row with no id or no text is skipped.
 */
export function parseLawText(body: unknown): ServedLawText | null {
  if (!body || typeof body !== 'object') return null;
  const { articles, total, article_ids: ids } = body as { articles?: unknown; total?: unknown; article_ids?: unknown };
  if (!Array.isArray(articles)) return null;

  const served: ServedArticle[] = [];
  let chars = 0;
  let complete = true;
  for (const row of articles) {
    if (!row || typeof row !== 'object') {
      complete = false;
      continue;
    }
    const { article_id: id, text } = row as { article_id?: unknown; text?: unknown };
    if (typeof id !== 'string' || !id || typeof text !== 'string') {
      complete = false;
      continue;
    }
    if (chars + text.length > SERVED_CHARS_MAX) {
      complete = false;
      // A law that is one long article is served up to the limit, cut at a line.
      if (served.length === 0) {
        const cut = text.slice(0, SERVED_CHARS_MAX);
        const line = cut.lastIndexOf('\n');
        served.push({ article_id: id, text: line > 0 ? cut.slice(0, line) : cut });
      }
      break;
    }
    served.push({ article_id: id, text });
    chars += text.length;
  }

  const count = typeof total === 'number' && Number.isFinite(total) && total >= served.length ? total : served.length;
  const articleIds = parseArticleIds(ids);
  return { articles: served, total: count, complete, ...(articleIds && { articleIds }) };
}

function remember(lawId: string, text: ServedLawText, now: number): void {
  forget(lawId);
  const chars = charsOf(text.articles) + (text.articleIds ?? []).reduce((sum, id) => sum + id.length, 0);
  if (chars > CACHE_CHARS_MAX) return;
  cache.set(lawId, { text, chars, at: now });
  heldChars += chars;
  for (const [oldest, entry] of cache) {
    if (heldChars <= CACHE_CHARS_MAX) break;
    cache.delete(oldest);
    heldChars -= entry.chars;
  }
}

function forget(lawId: string): void {
  const held = cache.get(lawId);
  if (!held) return;
  cache.delete(lawId);
  heldChars -= held.chars;
}

async function ask(apiUrl: string, lawId: string, clientAddress: string | null, deps: Deps): Promise<LawTextRead> {
  const url = `${apiUrl}/laws/${encodeURIComponent(lawId)}/articles/`;
  let reason: string;
  try {
    const res = await deps.fetchImpl(url, {
      cache: 'no-store',
      signal: AbortSignal.timeout(TEXT_TIMEOUT_MS),
      headers: headersForReader(clientAddress),
    });
    if (res.ok) {
      const text = parseLawText(await res.json());
      if (text) {
        remember(lawId, text, deps.now());
        return { kind: 'found', text };
      }
      reason = 'malformed body';
    } else {
      reason = `HTTP ${res.status}`;
    }
  } catch (err) {
    reason = err instanceof Error ? err.message : String(err);
  }

  // A refused or failed refresh keeps the copy already held.
  const held = cache.get(lawId);
  if (held) return { kind: 'found', text: held.text };
  return { kind: 'unavailable', reason };
}

/**
 * The text of one law for the page being served. `clientAddress` is the
 * visitor's address (`clientAddress()` below), or null when it is not known:
 * the read is then counted against the web server's own address.
 */
export async function readLawText(
  apiUrl: string,
  lawId: string,
  clientAddress: string | null,
  deps: Deps = { fetchImpl: fetch, now: Date.now },
): Promise<LawTextRead> {
  try {
    const held = cache.get(lawId);
    if (held && deps.now() - held.at < TEXT_TTL_MS) {
      cache.delete(lawId);
      cache.set(lawId, held);
      return { kind: 'found', text: held.text };
    }

    const running = inflight.get(lawId);
    if (running) return await running;

    const read = ask(apiUrl, lawId, clientAddress, deps).finally(() => inflight.delete(lawId));
    inflight.set(lawId, read);
    return await read;
  } catch (err) {
    return { kind: 'unavailable', reason: err instanceof Error ? err.message : String(err) };
  }
}

const PRIVATE_V4 = [
  /^10\./,
  /^127\./,
  /^169\.254\./,
  /^192\.168\./,
  /^172\.(1[6-9]|2\d|3[01])\./,
  /^100\.(6[4-9]|[7-9]\d|1[01]\d|12[0-7])\./,
];

function isPublicAddress(value: string): boolean {
  const family = isIP(value);
  if (family === 4) return !PRIVATE_V4.some((range) => range.test(value));
  if (family === 6) {
    const lower = value.toLowerCase();
    return !(lower === '::1' || lower === '::' || /^f[cd]/.test(lower) || /^fe[89ab]/.test(lower));
  }
  return false;
}

/** What a read for the page being served sends, so that it is counted as the visitor's own. */
export function headersForReader(address: string | null): Record<string, string> {
  return {
    Accept: 'application/json',
    ...(address && { Origin: SITE_ORIGIN, 'X-Forwarded-For': address }),
  };
}

/**
 * The visitor's address from the request's headers, or null.
 *
 * `CF-Connecting-IP` is set by the edge and cannot be supplied by the visitor.
 * Without it, the rightmost public address of `X-Forwarded-For` is used: a
 * visitor can write the left of that header, never its right, which the last
 * proxy appends. Anything that is not an address literal is refused, so a
 * header's value is never passed on as written.
 */
export function clientAddress(header: (name: string) => string | null | undefined): string | null {
  const edge = header('cf-connecting-ip')?.trim();
  if (edge && isPublicAddress(edge)) return edge;

  const hops = (header('x-forwarded-for') ?? '').split(',');
  for (let i = hops.length - 1; i >= 0; i -= 1) {
    const hop = hops[i].trim();
    if (isPublicAddress(hop)) return hop;
  }
  return null;
}

/** For tests: drop everything held. */
export function resetLawTextForTests(): void {
  cache.clear();
  inflight.clear();
  heldChars = 0;
}

/** For tests: how much is held. */
export function lawTextHeldForTests(): { laws: number; chars: number } {
  return { laws: cache.size, chars: heldChars };
}
