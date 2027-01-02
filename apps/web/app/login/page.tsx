'use client';

import { Suspense, useState, useEffect } from 'react';
import { useSearchParams, useRouter } from 'next/navigation';
import { SignUp } from '@janua/nextjs';
import { Button } from '@tezca/ui';
import { useLang } from '@/components/providers/LanguageContext';
import { FormNotice } from '@/components/privacy/FormNotice';
import { useAuth } from '@/components/providers/AuthContext';
import { trackEvent } from '@/lib/analytics/posthog';
import { JanuaProvider } from '@/lib/janua';
import { safeReturnPath } from '@/lib/return-path';
import { forgetSignUpTokens, ssoUrl } from '@/lib/session';

/** The library's own defaults, /terms and /privacy, are not pages of this site. */
const LEGAL_PAGES = { termsUrl: '/terminos', privacyUrl: '/privacidad' };

const content = {
    es: {
        signIn: 'Iniciar sesión',
        signUp: 'Crear cuenta',
        switchToSignUp: '¿No tienes cuenta? Regístrate',
        switchToSignIn: '¿Ya tienes cuenta? Inicia sesión',
    },
    en: {
        signIn: 'Sign in',
        signUp: 'Create account',
        switchToSignUp: "Don't have an account? Sign up",
        switchToSignIn: 'Already have an account? Sign in',
    },
    nah: {
        signIn: 'Xicalaqui',
        signUp: 'Xicchihua motocaitl',
        switchToSignUp: '¿Ahmo ticpiya motocaitl? Ximomachiyoti',
        switchToSignIn: '¿Ye ticpiya motocaitl? Xicalaqui',
    },
};

type AuthMode = 'signin' | 'signup';

function LoginForm() {
    const { lang } = useLang();
    const t = content[lang];
    const { isAuthenticated } = useAuth();
    const router = useRouter();
    const searchParams = useSearchParams();
    const [mode, setMode] = useState<AuthMode>('signin');

    const redirectTo = safeReturnPath(searchParams.get('redirect'));
    const signInHref = ssoUrl(redirectTo, lang);

    useEffect(() => {
        if (isAuthenticated) {
            router.replace(redirectTo);
        }
    }, [isAuthenticated, router, redirectTo]);

    useEffect(() => {
        trackEvent('auth.login_page_viewed', { mode });
    // eslint-disable-next-line react-hooks/exhaustive-deps -- track once on mount
    }, []);

    if (isAuthenticated) return null;

    const title = mode === 'signin' ? t.signIn : t.signUp;

    // The form makes the account. Its own session is not one Tezca's API
    // accepts, so the person then signs in like everyone else.
    const afterSignUp = () => {
        trackEvent('funnel.account_created', {});
        forgetSignUpTokens();
        window.location.assign(signInHref);
    };

    return (
        <div className="flex min-h-[70vh] items-center justify-center px-4 py-12">
            <div className="w-full max-w-md space-y-6">
                <div className="text-center">
                    <h1 className="text-2xl font-bold">{title}</h1>
                    {mode === 'signin' && searchParams.has('error') && (
                        <p role="alert" lang="es" className="mt-2 text-sm text-destructive">
                            No se pudo iniciar sesión
                        </p>
                    )}
                </div>

                <div className="rounded-lg border border-border bg-background p-6 shadow-sm">
                    {mode === 'signin' ? (
                        // Not a <Link>: the address answers with a redirect to
                        // Janua, which must not be fetched ahead of the press.
                        <Button asChild className="w-full">
                            <a href={signInHref}>{t.signIn}</a>
                        </Button>
                    ) : (
                        <JanuaProvider>
                            <SignUp
                                onSuccess={afterSignUp}
                                redirectTo={signInHref}
                                socialProviders={{ google: false, github: false, microsoft: false, apple: false }}
                                {...LEGAL_PAGES}
                            />
                        </JanuaProvider>
                    )}
                    {mode === 'signup' && <FormNotice kind="account" className="mt-4" />}

                    <div className="mt-4 text-center">
                        <button
                            onClick={() => {
                                const newMode = mode === 'signin' ? 'signup' : 'signin';
                                trackEvent('auth.mode_switched', { from: mode, to: newMode });
                                setMode(newMode);
                            }}
                            className="text-sm text-muted-foreground hover:text-foreground transition-colors"
                        >
                            {mode === 'signin' ? t.switchToSignUp : t.switchToSignIn}
                        </button>
                    </div>
                </div>
            </div>
        </div>
    );
}

/** The query string is read inside, so this page needs a boundary of its own. */
export default function LoginPage() {
    return (
        <Suspense fallback={null}>
            <LoginForm />
        </Suspense>
    );
}
