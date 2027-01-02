/**
 * Counting visits with Umami, the program MADFAM runs itself (section 4 of the
 * privacy notice). The page tells this site's own server which page was opened,
 * and the server passes it on inside the cluster. No script of a third party, no
 * cookie, nothing stored in the browser.
 *
 * Two switches, both off unless set:
 * - `NEXT_PUBLIC_UMAMI_WEBSITE_ID` (build): the id this site is counted under.
 *   Without it a page sends nothing.
 * - `UMAMI_INTERNAL_URL` (server): where Umami listens. Without it the route
 *   answers 404.
 */

export const VISITS_PATH = '/api/visits';
export const VISITS_HOST = 'tezca.mx';

/** What a page sends, and all of it. */
export interface Visit {
    /** The path of the page, never what follows «?»: the search words travel there. */
    path: string;
    /** The site the person comes from, never the page of that site. */
    from?: string;
    screen?: string;
    language?: string;
}

/** The account and the office tools are not a public site, so they are not counted. */
const NOT_COUNTED = ['/admin', '/auth', '/cuenta'];

export function websiteId(): string | undefined {
    return process.env.NEXT_PUBLIC_UMAMI_WEBSITE_ID || undefined;
}

/** The path to count for an address of this site, or null when it is not counted. */
export function countedPath(address: string): string | null {
    if (!address.startsWith('/')) return null;
    let path: string;
    try {
        const url = new URL(address, `https://${VISITS_HOST}`);
        if (url.hostname !== VISITS_HOST) return null;
        path = url.pathname;
    } catch {
        return null;
    }
    const first = `/${path.split('/')[1]}`;
    return NOT_COUNTED.includes(first) ? null : path.slice(0, 500);
}

/** The other site an address belongs to, without its page or its words. */
export function otherSite(address: string): string | undefined {
    try {
        const url = new URL(address);
        if (url.protocol !== 'https:' && url.protocol !== 'http:') return undefined;
        return url.hostname === VISITS_HOST ? undefined : `${url.origin}/`;
    } catch {
        return undefined;
    }
}
