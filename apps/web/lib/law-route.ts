/**
 * Which law a request's path names, if it names one.
 *
 * Only the law's own page: `/leyes/<id>`, with or without a trailing slash.
 * Not the catalogue (`/leyes`), and not what hangs under a law, such as its
 * preview picture (`/leyes/<id>/opengraph-image`), which answers for itself.
 */
export function lawIdOfPath(pathname: string): string | null {
  const match = /^\/leyes\/([^/]+)\/?$/.exec(pathname);
  if (!match) return null;
  try {
    return decodeURIComponent(match[1]);
  } catch {
    // A malformed escape: the id as it came, as the page reads it.
    return match[1];
  }
}

/**
 * Where a request for a law that does not exist is rewritten to. No route
 * matches it, so Next answers with `app/not-found.tsx`.
 */
export const LAW_NOT_FOUND_PATH = '/__ley-no-encontrada__';
