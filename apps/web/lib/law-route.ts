/**
 * What a request's path names in a section: `<section>/<name>`, with or without
 * a trailing slash. Null for the section itself and for anything deeper.
 */
export function nameUnder(section: string, pathname: string): string | null {
  if (!pathname.startsWith(`${section}/`)) return null;
  const match = /^([^/]+)\/?$/.exec(pathname.slice(section.length + 1));
  return match ? decodeName(match[1]) : null;
}

/** A name as an address carries it. With a malformed escape, as it came. */
export function decodeName(value: string): string {
  try {
    return decodeURIComponent(value);
  } catch {
    return value;
  }
}

/**
 * Which law a request's path names, if it names one.
 *
 * Only the law's own page: `/leyes/<id>`, with or without a trailing slash.
 * Not the catalogue (`/leyes`), and not what hangs under a law, such as its
 * preview picture (`/leyes/<id>/opengraph-image`), which answers for itself.
 */
export function lawIdOfPath(pathname: string): string | null {
  return nameUnder('/leyes', pathname);
}

/**
 * Where a request for a law, state or category that does not exist is rewritten to. No route
 * matches it, so Next answers with `app/not-found.tsx`.
 */
export const LAW_NOT_FOUND_PATH = '/__ley-no-encontrada__';
