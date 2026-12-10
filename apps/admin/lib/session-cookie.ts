// Keep each cookie below browsers' 4096-byte limit including its attributes.
export const SESSION_COOKIE = "janua-session";
const PART_SIZE = 3800;
const MAX_PARTS = 3;

type Reader = { get(name: string): { value: string } | undefined };
type Writer = Reader & {
    set(name: string, value: string, options: {
        httpOnly: boolean; secure: boolean; sameSite: "lax"; path: string; maxAge: number;
    }): unknown;
};

export function readSessionCookie(store: Reader): string | undefined {
    const head = store.get(SESSION_COOKIE)?.value;
    if (!head?.startsWith("parts-")) return head;
    const match = /^parts-([23])$/.exec(head);
    if (!match) return undefined;
    const count = Number(match[1]);
    const parts: string[] = [];
    for (let i = 0; i < count; i++) {
        const part = store.get(SESSION_COOKIE + "." + i)?.value;
        if (!part || part.length > PART_SIZE || (i + 1 < count && part.length !== PART_SIZE)) {
            return undefined;
        }
        parts.push(part);
    }
    return parts.join("");
}

export function writeSessionCookie(store: Writer, signedSession: string): boolean {
    const count = Math.ceil(signedSession.length / PART_SIZE);
    if (!count || count > MAX_PARTS) return false;
    const options = {
        httpOnly: true, secure: process.env.NODE_ENV === "production", sameSite: "lax" as const,
        path: "/", maxAge: 60 * 60 * 24 * 7,
    };
    store.set(SESSION_COOKIE, count === 1 ? signedSession : "parts-" + count, options);
    for (let i = 0; i < MAX_PARTS; i++) {
        const name = SESSION_COOKIE + "." + i;
        if (count > 1 && i < count) {
            store.set(name, signedSession.slice(i * PART_SIZE, (i + 1) * PART_SIZE), options);
        } else if (store.get(name)) {
            store.set(name, "", { ...options, maxAge: 0 });
        }
    }
    if (count > 1) console.info("Tezca admin signed session cookie parts:", count);
    return true;
}
