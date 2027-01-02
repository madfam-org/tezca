'use client';

import { Suspense, useEffect } from 'react';
import { useRouter, useSearchParams } from 'next/navigation';
import { safeReturnPath, signInUrl } from '@/lib/return-path';
import { renewSession } from '@/lib/session';

/**
 * The last step of signing in. `/api/auth/callback` has kept the refresh token
 * and sends the browser here; this page gets the access token and goes on to
 * where the person was going, or back to /login when there is none.
 * `renewSession` gives up after ten seconds, so nobody waits for ever.
 */
function CallbackContent() {
    const router = useRouter();
    const next = safeReturnPath(useSearchParams().get('next'));

    useEffect(() => {
        let active = true;
        void renewSession().then((signedIn) => {
            if (active) router.replace(signedIn ? next : `${signInUrl(next)}&error=1`);
        });
        return () => {
            active = false;
        };
    }, [next, router]);

    return (
        <div className="flex min-h-[70vh] items-center justify-center px-4 py-12">
            <div role="status" className="text-center">
                <div aria-hidden="true" className="mx-auto mb-4 h-10 w-10 animate-spin rounded-full border-4 border-primary border-t-transparent motion-reduce:animate-none" />
                <h2 className="text-xl font-semibold">Completando inicio de sesión…</h2>
                <p className="mt-2 text-sm text-muted-foreground">Verificando tus credenciales</p>
            </div>
        </div>
    );
}

export default function AuthCallbackPage() {
    return (
        <Suspense
            fallback={
                <div className="flex min-h-[70vh] items-center justify-center">
                    <div className="h-10 w-10 animate-spin rounded-full border-4 border-primary border-t-transparent" />
                </div>
            }
        >
            <CallbackContent />
        </Suspense>
    );
}
