import { headers } from 'next/headers';
import { INTERNAL_API_URL } from '@/lib/config';
import { clientAddress } from '@/lib/law-text';

/**
 * An API answer that is the same for every reader, asked for while a page is
 * served and kept in memory.
 *
 * The request goes inside the cluster and carries the reader's address, as law
 * pages do (`lib/law-text.ts`). Without the address all readers of a page share
 * the allowance of one, and the page fails for everybody once it is spent.
 */
const TTL_MS = 60 * 60 * 1000;
const TIMEOUT_MS = 10_000;
const KEPT_MAX = 200;

const kept = new Map<string, { body: unknown; at: number }>();

/** For tests: drop everything held. */
export function resetSharedReads(): void {
  kept.clear();
}

/** The answer at `path`, or null when none was ever read. A failed refresh keeps the last one. */
export async function readShared<T>(path: string): Promise<T | null> {
  const held = kept.get(path);
  if (held && Date.now() - held.at < TTL_MS) return held.body as T;

  const requestHeaders = await headers();
  const address = clientAddress((name) => requestHeaders.get(name));
  try {
    const res = await fetch(`${INTERNAL_API_URL}${path}`, {
      cache: 'no-store',
      signal: AbortSignal.timeout(TIMEOUT_MS),
      headers: { Accept: 'application/json', ...(address && { 'X-Forwarded-For': address }) },
    });
    if (!res.ok) throw new Error(`HTTP ${res.status}`);
    const body = (await res.json()) as T;
    kept.delete(path);
    kept.set(path, { body, at: Date.now() });
    if (kept.size > KEPT_MAX) kept.delete(kept.keys().next().value!);
    return body;
  } catch (err) {
    console.warn(`[shared-read] ${path}: ${err instanceof Error ? err.message : String(err)}`);
    return held ? (held.body as T) : null;
  }
}
