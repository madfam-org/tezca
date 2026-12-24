'use client';

import { type ReactNode, useEffect, useState } from 'react';
import { useRouter } from 'next/navigation';
import { useJanua } from '@janua/nextjs';
import { Loader2 } from 'lucide-react';
import { useAuth } from '@/components/providers/AuthContext';
import { useLang } from '@/components/providers/LanguageContext';
import { signInUrl } from '@/lib/return-path';

/** How long to wait for Janua before treating the person as signed out. */
const MAX_WAIT_MS = 10_000;
const LOOK_EVERY_MS = 250;

const content = {
    es: 'Verificando tu sesión…',
    en: 'Checking your session…',
    // No Nahuatl translation yet: Spanish, like the sign-in callback page.
    nah: 'Verificando tu sesión…',
};

/**
 * Shows a page to signed-in people and sends everyone else to /login, with the
 * way back. `app/cuenta/layout.tsx` puts it around every account page.
 *
 * Use this instead of `Protect` from `@janua/nextjs`: in 0.1.6 the provider
 * reports `isLoading: false` before it has asked who the person is, and
 * `Protect` redirects at that moment. The provider does not say when a session
 * was refused either, but the SDK then clears the stored token. So while there
 * is a token and no user yet, this waits; without a token, nobody is signed in.
 */
export function RequireSignIn({ children }: { children: ReactNode }) {
    const { client, isLoading } = useJanua();
    const { isAuthenticated } = useAuth();
    const { lang } = useLang();
    const router = useRouter();
    const [signedOut, setSignedOut] = useState(false);

    useEffect(() => {
        if (isLoading || isAuthenticated) return;
        let active = true;
        const start = Date.now();
        const look = async () => {
            const token = await client.getAccessToken();
            if (active && (!token || Date.now() - start >= MAX_WAIT_MS)) setSignedOut(true);
        };
        void look();
        const timer = setInterval(look, LOOK_EVERY_MS);
        return () => {
            active = false;
            clearInterval(timer);
        };
    }, [client, isLoading, isAuthenticated]);

    useEffect(() => {
        if (!signedOut || isAuthenticated) return;
        const { pathname, search, hash } = window.location;
        router.replace(signInUrl(pathname + search + hash));
    }, [signedOut, isAuthenticated, router]);

    if (isAuthenticated) return <>{children}</>;

    return (
        <div role="status" className="flex min-h-[70vh] flex-col items-center justify-center gap-4 px-4 py-12">
            <Loader2 aria-hidden="true" className="h-8 w-8 animate-spin text-primary motion-reduce:animate-none" />
            <p className="text-sm text-muted-foreground">{content[lang]}</p>
        </div>
    );
}
