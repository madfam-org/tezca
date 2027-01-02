/**
 * The access token of the person signed in, as `lib/session.ts` keeps it in
 * this browser. Every call to Tezca's API on a person's behalf reads it here.
 */
export const TOKEN_KEY = 'janua_token';

/** The token as stored, which may have expired. */
export function storedToken(): string | null {
    if (typeof document !== 'undefined') {
        const match = document.cookie.match(/(?:^|;\s*)janua_token=([^;]*)/);
        if (match) return decodeURIComponent(match[1]);
    }
    if (typeof localStorage !== 'undefined' && typeof localStorage.getItem === 'function') {
        try {
            return localStorage.getItem(TOKEN_KEY);
        } catch {
            return null;
        }
    }
    return null;
}

/** What a token says, or null when it cannot be read. The API verifies it; this does not. */
export function readClaims(token: string): Record<string, unknown> | null {
    try {
        const parts = token.split('.');
        if (parts.length !== 3) return null;
        const bytes = Uint8Array.from(atob(parts[1].replace(/-/g, '+').replace(/_/g, '/')), (c) => c.charCodeAt(0));
        return JSON.parse(new TextDecoder().decode(bytes));
    } catch {
        return null;
    }
}

/** Milliseconds until a token expires. One that names no time never does. */
export function msLeft(token: string): number {
    const exp = readClaims(token)?.exp;
    return typeof exp === 'number' ? exp * 1000 - Date.now() : Infinity;
}

/** The token to send to the API, or null when there is none that it would accept. */
export function getAuthToken(): string | null {
    const token = storedToken();
    return token && msLeft(token) > 0 ? token : null;
}
