/** Where a person lands after signing in when no page on this site was asked for. */
const DEFAULT_RETURN_PATH = '/cuenta';

/**
 * The page to go back to after signing in, read from the address bar. Only a
 * path on this site is accepted; anything else becomes the account page.
 */
export function safeReturnPath(value: string | null): string {
    if (!value?.startsWith('/')) return DEFAULT_RETURN_PATH;
    const base = 'https://this-site.invalid';
    try {
        // The browser's own parser decides: it drops tabs and reads "\" as "/".
        const url = new URL(value, base);
        const path = url.pathname + url.search + url.hash;
        return url.origin === base && !path.startsWith('//') ? path : DEFAULT_RETURN_PATH;
    } catch {
        return DEFAULT_RETURN_PATH;
    }
}

/** The sign-in page, with the way back to `path`. */
export function signInUrl(path: string): string {
    return `/login?redirect=${encodeURIComponent(path)}`;
}
