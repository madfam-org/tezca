'use client';

import { type ReactNode, useEffect } from 'react';
import { useRouter } from 'next/navigation';
import { Loader2 } from 'lucide-react';
import { useAuth } from '@/components/providers/AuthContext';
import { useLang } from '@/components/providers/LanguageContext';
import { signInUrl } from '@/lib/return-path';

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
 * While a session is being renewed it waits. `lib/session.ts` gives up after
 * ten seconds, so nobody waits for ever.
 */
export function RequireSignIn({ children }: { children: ReactNode }) {
    const { isAuthenticated, isChecking } = useAuth();
    const { lang } = useLang();
    const router = useRouter();

    useEffect(() => {
        if (isAuthenticated || isChecking) return;
        const { pathname, search, hash } = window.location;
        router.replace(signInUrl(pathname + search + hash));
    }, [isAuthenticated, isChecking, router]);

    if (isAuthenticated) return <>{children}</>;

    return (
        <div role="status" className="flex min-h-[70vh] flex-col items-center justify-center gap-4 px-4 py-12">
            <Loader2 aria-hidden="true" className="h-8 w-8 animate-spin text-primary motion-reduce:animate-none" />
            <p className="text-sm text-muted-foreground">{content[lang]}</p>
        </div>
    );
}
