import { readSessionCookie, writeSessionCookie, SESSION_COOKIE } from "@/lib/session-cookie";

function jar() {
    const values = new Map<string, { value: string }>();
    return {
        get: (name: string) => values.get(name),
        set(name: string, value: string, options: { maxAge: number }) {
            if (options.maxAge === 0) values.delete(name);
            else values.set(name, { value });
        },
        values,
    };
}

describe("bounded HTTP-only Janua sessions", () => {
    it("round trips large sessions and preserves the single cookie format on renewal", () => {
        const store = jar();
        const value = "a".repeat(8000);
        expect(writeSessionCookie(store, value)).toBe(true);
        expect(readSessionCookie(store)).toBe(value);
        expect(writeSessionCookie(store, "small.jwt.value")).toBe(true);
        expect([...store.values.keys()]).toEqual([SESSION_COOKIE]);
        expect(readSessionCookie(store)).toBe("small.jwt.value");
    });

    it("rejects missing parts, missing heads and oversized writes", () => {
        const store = jar();
        expect(writeSessionCookie(store, "b".repeat(12000))).toBe(false);
        expect(store.values.size).toBe(0);
        writeSessionCookie(store, "a".repeat(5000));
        store.values.delete(SESSION_COOKIE + ".1");
        expect(readSessionCookie(store)).toBeUndefined();
        store.values.delete(SESSION_COOKIE);
        expect(readSessionCookie(store)).toBeUndefined();
    });
});
