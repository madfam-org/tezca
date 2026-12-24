"use client";

import { type ComponentProps, useEffect, useLayoutEffect, useMemo } from "react";
import { setTokenSource } from "./api";
import { serverSafeJanuaConfig } from "./janua-config";

// Re-export Janua components for use across the app
export { UserButton, SignInForm, useJanua, useAuth } from "@janua/nextjs";

// Import for internal use
import { JanuaProvider as BaseJanuaProvider, useJanua } from "@janua/nextjs";

/**
 * App-wide `<JanuaProvider>`. The root layout is a server component, so the
 * server/browser decision happens here, at render time in this client module:
 * on the server the client is built with `autoRefreshTokens: false` (see
 * `lib/janua-config.ts` — the SDK leaks one interval per server render), in
 * the browser the layout's config (`autoRefreshTokens: true`) passes through
 * unchanged.
 */
export function JanuaProvider({
    config,
    ...rest
}: ComponentProps<typeof BaseJanuaProvider>) {
    const effectiveConfig = useMemo(() => serverSafeJanuaConfig(config), [config]);
    return <BaseJanuaProvider {...rest} config={effectiveConfig} />;
}

/**
 * AdminAuthBridge — transparent wrapper that wires the Janua SDK's
 * access-token getter into the api.ts fetcher via setTokenSource().
 *
 * On mount, checks the local /api/auth/me endpoint (which validates the
 * janua-session cookie server-side) to hydrate SDK state without making
 * a direct browser XHR to auth.madfam.io (which fails with CORS).
 */
export function AdminAuthBridge({ children }: { children: React.ReactNode }) {
    const { client } = useJanua();

    useEffect(() => {
        const sessionChanged = /(?:^|;\s*)janua-session-changed=1(?:;|$)/.test(document.cookie);
        if (sessionChanged) {
            document.cookie = "janua-session-changed=; path=/; max-age=0";
            localStorage.removeItem("janua_access_token");
            localStorage.removeItem("janua_refresh_token");
            localStorage.removeItem("janua_token_expires_at");
        }
        if (sessionChanged || !localStorage.getItem("janua_access_token")) {
            fetch("/api/auth/me", { cache: "no-store" })
                .then((res) => {
                    if (!res.ok) return;
                    return res.json();
                })
                .then((data) => {
                    if (data?.authenticated && data.access_token) {
                        localStorage.setItem("janua_access_token", data.access_token);
                        if (data.refresh_token) {
                            localStorage.setItem("janua_refresh_token", data.refresh_token);
                        }
                        if (data.expires_at) {
                            localStorage.setItem(
                                "janua_token_expires_at",
                                String(data.expires_at)
                            );
                        }
                        // Reload so JanuaProvider picks up the hydrated tokens
                        window.location.reload();
                    }
                })
                .catch(() => {
                    // session check failed — user will see sign-in page
                });
        }
    }, []);

    useLayoutEffect(() => {
        if (client) {
            setTokenSource(() => client.getAccessToken());
        }
    }, [client]);

    return <>{children}</>;
}

/**
 * useAdminAuth — convenience hook wrapping Janua auth state.
 */
export function useAdminAuth() {
    const janua = useJanua();
    return {
        isAuthenticated: !!janua?.user,
        isLoading: janua?.isLoading ?? false,
        user: janua?.user ?? null,
        signOut: janua?.signOut ?? null,
    };
}
