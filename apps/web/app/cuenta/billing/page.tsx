'use client';

import { useEffect } from 'react';
import Link from 'next/link';
import { CreditCard, ExternalLink, Settings } from 'lucide-react';
import { Button } from '@tezca/ui';
import { useAuth } from '@/components/providers/AuthContext';
import { useLang } from '@/components/providers/LanguageContext';
import { MONETIZATION_ENABLED } from '@/lib/config';
import { hasPaidAccess, MANAGE_PLAN_URL } from '@/lib/billing';
import { renewSession } from '@/lib/session';
import { accountMessages } from '@/lib/account-messages';
import { InterestGate } from '@/components/InterestGate';
import { TierComparison } from '@/components/TierComparison';

/**
 * /cuenta/billing — current plan, and the way to Dhanam's billing page.
 *
 * Track 4 of FEATURE_PARITY_PLAN_2026-04-27 §3.3. Tezca calls Dhanam for
 * everything billing-related — never holds Stripe keys, never minted
 * subscriptions itself. The Tezca side of this is purely the customer-
 * facing surface that links into Dhanam's checkout + customer portal.
 *
 * Two display modes:
 *   1. MONETIZATION_ENABLED=false (default) — Show "billing not yet active"
 *      InterestGate. Customers can register interest; no checkout link.
 *   2. MONETIZATION_ENABLED=true — Show current plan and (when paid) the
 *      customer-portal link. Payment history lives on Dhanam's page.
 */

const content = {
    es: {
        title: 'Facturación',
        currentPlan: 'Plan actual',
        upgrade: 'Cambiar de plan',
        managePayment: 'Administrar pago en Dhanam',
        billingPortal: 'Abrir portal de cliente',
        portalDesc: 'Cambia tu método de pago, consulta tu historial de pagos o cancela tu suscripción.',
        notActiveTitle: 'La facturación aún no está activa',
        notActiveBody: 'Estamos preparando los planes pagados. Regístrate para enterarte cuando estén disponibles.',
        notActiveFeatureKey: 'billing',
        helpText: '¿Preguntas sobre facturación? Escríbenos a',
        helpEmail: 'support@madfam.io',
    },
    en: {
        title: 'Billing',
        currentPlan: 'Current plan',
        upgrade: 'Change plan',
        managePayment: 'Manage payment in Dhanam',
        billingPortal: 'Open customer portal',
        portalDesc: 'Change your payment method, see your payment history, or cancel your subscription.',
        notActiveTitle: 'Billing is not yet active',
        notActiveBody: 'Paid plans are coming soon. Register to be notified when they go live.',
        notActiveFeatureKey: 'billing',
        helpText: 'Questions about billing? Email us at',
        helpEmail: 'support@madfam.io',
    },
    nah: {
        title: 'Tlatlaxtlahuīliztli',
        currentPlan: 'Notlaxtlahuīl ic axcān',
        upgrade: 'Xicpatla notlaxtlahuīl',
        managePayment: 'Xicyectlali tlaxtlahuīliztli ic Dhanam',
        billingPortal: 'Xictlapo notlatequi',
        portalDesc: 'Cambia tu método de pago, consulta tu historial de pagos o cancela tu suscripción.',
        notActiveTitle: 'Tlatlaxtlahuīliztli ahmocān',
        notActiveBody: 'Tic chiuhtihuitz tlaxtlahuīlmeh. Xicalaqui ic tic mati quēman.',
        notActiveFeatureKey: 'billing',
        helpText: '¿Tlein ticnequi? Xitech ilhui',
        helpEmail: 'support@madfam.io',
    },
};

export default function BillingPage() {
    const { lang } = useLang();
    const t = content[lang];

    return (
        <main className="mx-auto max-w-3xl px-4 py-10 sm:px-6">
            <h1 className="text-2xl font-bold mb-8">{t.title}</h1>
            {MONETIZATION_ENABLED ? <ActiveBilling t={t} /> : <InactiveBilling t={t} />}

            <div className="mt-10 text-sm text-muted-foreground">
                {t.helpText}{' '}
                <a href={`mailto:${t.helpEmail}`} className="text-primary hover:underline">
                    {t.helpEmail}
                </a>
            </div>
        </main>
    );
}

// ── Active billing surface ──────────────────────────────────────────────

/** Dhanam sends the buyer back before the plan has always reached Janua. */
const READ_PLAN_AFTER_MS = [0, 5_000, 15_000, 30_000, 60_000];

/** Keep reading the person's plan for the first minute on the page. */
function useFreshPlan() {
    useEffect(() => {
        const timers = READ_PLAN_AFTER_MS.map((ms) => setTimeout(() => void renewSession(), ms));
        return () => timers.forEach(clearTimeout);
    }, []);
}

function ActiveBilling({ t }: { t: typeof content.es }) {
    const { tier } = useAuth();
    const { lang } = useLang();
    useFreshPlan();
    const isPaid = hasPaidAccess(tier);

    return (
        <>
            <CurrentPlanCard t={t} />

            {/* Manage payment — Dhanam-hosted billing page */}
            {isPaid && (
                <div className="rounded-lg border border-border bg-background p-6 mb-6">
                    <div className="flex items-start gap-3">
                        <div className="rounded-full bg-primary/10 p-2 shrink-0">
                            <Settings className="h-5 w-5 text-primary" />
                        </div>
                        <div className="flex-1">
                            <p className="font-semibold mb-1">{t.managePayment}</p>
                            <p className="text-sm text-muted-foreground mb-3">
                                {t.portalDesc}
                            </p>
                            <a href={MANAGE_PLAN_URL} target="_blank" rel="noopener noreferrer">
                                <Button variant="outline" size="sm" className="gap-2">
                                    {t.billingPortal}
                                    <ExternalLink className="h-3.5 w-3.5" />
                                </Button>
                            </a>
                        </div>
                    </div>
                </div>
            )}

            {/* Upgrade prompt for unpaid */}
            {!isPaid && (
                <div className="mb-8">
                    <p lang={lang === 'en' ? 'en' : 'es'} className="mb-6 text-sm text-muted-foreground">
                        {accountMessages(lang).plan.justPaid}
                    </p>
                    <h2 className="text-lg font-bold mb-4">{t.upgrade}</h2>
                    <TierComparison />
                </div>
            )}
        </>
    );
}

function CurrentPlanCard({ t }: { t: typeof content.es }) {
    const { tier } = useAuth();
    return (
        <div className="rounded-lg border border-border bg-background p-6 mb-6">
            <div className="flex items-start justify-between gap-4">
                <div>
                    <p className="text-sm text-muted-foreground mb-1">{t.currentPlan}</p>
                    <p className="text-xl font-semibold capitalize">{tier}</p>
                </div>
                <Link href="/precios">
                    <Button variant="outline" size="sm" className="gap-2">
                        <CreditCard className="h-4 w-4" />
                        {t.upgrade}
                    </Button>
                </Link>
            </div>
        </div>
    );
}

// ── Inactive billing (pre-monetization) ──────────────────────────────

function InactiveBilling({ t }: { t: typeof content.es }) {
    return (
        <div className="rounded-lg border border-border bg-background p-6">
            <h2 className="text-lg font-bold mb-2">{t.notActiveTitle}</h2>
            <p className="text-sm text-muted-foreground mb-6">{t.notActiveBody}</p>
            <InterestGate
                variant="inline"
                featureKey={t.notActiveFeatureKey}
                sourcePage="/cuenta/billing"
            />
        </div>
    );
}
