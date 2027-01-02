import { websiteId } from '@/lib/visits';
import { headersFor, messageFor, refuses } from '@/lib/visits-collect';

/**
 * Where a page says that it was opened. What may be passed on is decided in
 * `lib/visits-collect.ts`. Nothing is stored here, and a page never waits for
 * Umami nor fails with it: when it is away, the visit is not counted.
 */
export const dynamic = 'force-dynamic';

const nothing = (status: number) => new Response(null, { status, headers: { 'cache-control': 'no-store' } });

// A ceiling for the whole process. One per visitor would mean keeping addresses.
const MAX_A_MINUTE = 600;
let minute = 0;
let passedOn = 0;

function underCeiling(): boolean {
    const now = Math.floor(Date.now() / 60_000);
    if (now !== minute) {
        minute = now;
        passedOn = 0;
    }
    passedOn += 1;
    return passedOn <= MAX_A_MINUTE;
}

export async function POST(request: Request): Promise<Response> {
    const engine = process.env.UMAMI_INTERNAL_URL;
    const website = websiteId();
    if (!engine || !website) return nothing(404);
    if (refuses(request.headers)) return nothing(204);

    const message = messageFor(await request.text().catch(() => ''), website);
    if (!message) return nothing(400);
    const headers = headersFor(request.headers);
    if (!headers || !underCeiling()) return nothing(204);

    await fetch(new URL('/api/send', engine), {
        method: 'POST',
        headers,
        body: JSON.stringify(message),
        signal: AbortSignal.timeout(2_000),
        cache: 'no-store',
    }).catch(() => {});
    return nothing(204);
}
