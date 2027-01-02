import { countedPath, otherSite, VISITS_HOST } from '@/lib/visits';

/**
 * What this site's server passes on to Umami. The message is built again from
 * the names below, so what a page sends under any other name goes nowhere.
 */

/** The edge's own code for a country it could not tell. */
const UNKNOWN_COUNTRY = 'XX';
const MAX_BODY = 2_000;

/** A browser that says «Do Not Track», or its newer form, is not counted. */
export function refuses(headers: Headers): boolean {
    return headers.get('dnt') === '1' || headers.get('sec-gpc') === '1';
}

function matching(value: unknown, pattern: RegExp): string | undefined {
    return typeof value === 'string' && pattern.test(value) ? value : undefined;
}

/** The message for Umami, or null when the page sent nothing that can be counted. */
export function messageFor(raw: string, website: string) {
    if (raw.length > MAX_BODY) return null;
    let sent: Record<string, unknown>;
    try {
        sent = JSON.parse(raw);
    } catch {
        return null;
    }
    const url = typeof sent?.path === 'string' ? countedPath(sent.path) : null;
    if (!url) return null;
    return {
        type: 'event',
        payload: {
            website,
            hostname: VISITS_HOST,
            url,
            referrer: typeof sent.from === 'string' ? otherSite(sent.from) : undefined,
            screen: matching(sent.screen, /^\d{2,5}x\d{2,5}$/),
            language: matching(sent.language, /^[A-Za-z]{2,3}(-[A-Za-z0-9]{2,8})*$/),
        },
    };
}

/**
 * The headers for Umami. It makes the day's anonymous mark of a visitor from the
 * address and the browser, and keeps neither the address nor the browser's text.
 *
 * The country always goes: without one, Umami would look the address up and keep
 * the region and the city as well.
 */
export function headersFor(from: Headers): Headers | null {
    const address = from.get('cf-connecting-ip')?.trim();
    const agent = from.get('user-agent');
    // Without both, every visitor would look like this server.
    if (!address || !agent) return null;
    const country = from.get('cf-ipcountry') ?? '';
    return new Headers({
        'content-type': 'application/json',
        'user-agent': agent,
        'cf-connecting-ip': address,
        'cf-ipcountry': /^[A-Z]{2}$/.test(country) ? country : UNKNOWN_COUNTRY,
    });
}
