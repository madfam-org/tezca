'use client';

import { useEffect, useState } from 'react';
import Link from 'next/link';
import { Card, CardContent } from '@tezca/ui';
import { Building2, Scale, Home } from 'lucide-react';
import { api } from '@/lib/api';
import type { DashboardStats } from '@tezca/lib';
import { useLang, LOCALE_MAP, type Lang } from '@/components/providers/LanguageContext';

const content = {
    es: {
        heading: 'Leyes por nivel de gobierno',
        subtitle: 'Explora leyes federales, estatales y municipales',
        loadError: 'No se pudieron cargar las estadísticas.',
        withText: (registered: string) => `con texto, de ${registered} registradas`,
        onRecord: 'registradas',
        municipalitiesCovered: 'municipios cubiertos',
        ofMunicipalities: (total: string) => `de ${total} municipios en el país`,
        includesNonLeg: (count: string) => `Incluye ${count} leyes de otros poderes`,
    },
    en: {
        heading: 'Laws by level of government',
        subtitle: 'Explore federal, state, and municipal laws',
        loadError: 'Could not load statistics.',
        withText: (registered: string) => `with text, of ${registered} on record`,
        onRecord: 'on record',
        municipalitiesCovered: 'municipalities covered',
        ofMunicipalities: (total: string) => `of ${total} municipalities in the country`,
        includesNonLeg: (count: string) => `Includes ${count} non-legislative laws`,
    },
    nah: {
        heading: 'Tlanextīliztli Altepetl',
        subtitle: 'Xictlaixmati federal, altepetl, ihuan calpulli tenahuatilli',
        loadError: 'Ahmo huelītic in tlanextīliztli.',
        municipalitiesCovered: 'calpulli tlanextīlli',
        ofMunicipalities: (total: string) => `ipan ${total} calpulli in tlālticpac`,
        includesNonLeg: (count: string) => `Quināmiqui ${count} ahmo tenahuatīlli`,
    },
};

const jurisdictionNames: Record<Lang, Record<string, string>> = {
    es: { federal: 'Federal', state: 'Estatal', municipal: 'Municipal' },
    en: { federal: 'Federal', state: 'State', municipal: 'Municipal' },
    nah: { federal: 'Federal', state: 'Altepetl', municipal: 'Calpulli' },
};

const jurisdictionConfig = [
    {
        id: 'federal' as const,
        nameKey: 'federal',
        Icon: Scale,
        countKey: 'federal_count' as const,
        colorClass: 'primary',
        gradient: 'from-primary-500 to-primary-600',
        href: '/leyes?jurisdiction=federal',
    },
    {
        id: 'state' as const,
        nameKey: 'state',
        Icon: Building2,
        countKey: 'state_count' as const,
        colorClass: 'secondary',
        gradient: 'from-secondary-500 to-secondary-600',
        href: '/leyes?jurisdiction=state',
    },
    {
        id: 'municipal' as const,
        nameKey: 'municipal',
        Icon: Home,
        countKey: 'municipal_count' as const,
        colorClass: 'accent',
        gradient: 'from-accent-500 to-accent-600',
        href: '/leyes?jurisdiction=municipal',
    },
];

export function JurisdictionCards() {
    const { lang } = useLang();
    const t = content[lang];
    // No speaker has checked these words in Náhuatl, so that page shows the Spanish.
    const counted = lang === 'en' ? content.en : content.es;
    const countLang = lang === 'nah' ? 'es' : undefined;
    const names = jurisdictionNames[lang];
    const locale = LOCALE_MAP[lang];
    const [stats, setStats] = useState<DashboardStats | null>(null);
    const [loading, setLoading] = useState(true);
    const [error, setError] = useState(false);

    useEffect(() => {
        api.getStats()
            .then(setStats)
            .catch(() => setError(true))
            .finally(() => setLoading(false));
    }, []);

    return (
        <div className="mx-auto max-w-7xl px-4 sm:px-6 py-10 sm:py-16">
            <div className="mb-12 text-center">
                <h2 className="font-display text-3xl font-bold text-foreground sm:text-4xl">
                    {t.heading}
                </h2>
                <p className="mt-3 text-lg text-muted-foreground">
                    {t.subtitle}
                </p>
            </div>

            {loading ? (
                <div className="grid gap-6 sm:grid-cols-2 lg:grid-cols-3">
                    {[...Array(3)].map((_, i) => (
                        <div key={i} className="h-64 rounded-xl bg-muted animate-pulse" />
                    ))}
                </div>
            ) : error ? (
                <p className="text-center text-muted-foreground">{t.loadError}</p>
            ) : (
            <div className="grid gap-6 sm:grid-cols-2 lg:grid-cols-3">
                {jurisdictionConfig.map((jurisdiction) => {
                    const registered = stats ? stats[jurisdiction.countKey] : 0;
                    const withText = stats?.with_text?.[jurisdiction.id];
                    const municipal = jurisdiction.id === 'municipal' ? stats?.coverage?.municipal : undefined;

                    return (
                        <Link
                            key={jurisdiction.id}
                            href={jurisdiction.href}
                            className="group block transition-transform hover:-translate-y-1"
                        >
                            <Card className="relative h-full overflow-hidden border-2 transition-all hover:border-primary-300 hover:shadow-lg">
                                {/* Background gradient */}
                                <div className={`absolute inset-0 bg-gradient-to-br ${jurisdiction.gradient} opacity-5`} />

                                <CardContent className="relative p-5 sm:p-8">
                                    {/* Icon */}
                                    <div className={`mb-6 inline-flex rounded-xl bg-gradient-to-br ${jurisdiction.gradient} p-4 shadow-lg`}>
                                        <jurisdiction.Icon className="h-10 w-10 text-white" />
                                    </div>

                                    {/* Name */}
                                    <h3 className="font-display text-2xl font-bold text-foreground mb-4">
                                        {names[jurisdiction.nameKey]}
                                    </h3>

                                    {/* Stats */}
                                    <div className="space-y-4">
                                        <div className="flex items-baseline gap-3">
                                            <span className="font-display text-4xl font-bold text-foreground">
                                                {(withText ?? registered).toLocaleString(locale)}
                                            </span>
                                            <span lang={countLang} className="text-base text-muted-foreground">
                                                {withText === undefined
                                                    ? counted.onRecord
                                                    : counted.withText(registered.toLocaleString(locale))}
                                            </span>
                                        </div>

                                        {/* Non-legislative sub-line for state */}
                                        {jurisdiction.id === 'state' && stats?.non_legislative_count != null && stats.non_legislative_count > 0 && (
                                            <p className="text-xs text-muted-foreground">
                                                {t.includesNonLeg(stats.non_legislative_count.toLocaleString(locale))}
                                            </p>
                                        )}

                                        {municipal && (
                                            <div className="space-y-2">
                                                <p className="text-sm text-muted-foreground">
                                                    {municipal.cities_covered} {t.municipalitiesCovered}
                                                </p>
                                                <p className="text-xs text-muted-foreground/70">
                                                    {t.ofMunicipalities(municipal.total_municipalities?.toLocaleString(locale) ?? '0')}
                                                </p>
                                            </div>
                                        )}
                                    </div>
                                </CardContent>
                            </Card>
                        </Link>
                    );
                })}
            </div>
            )}
        </div>
    );
}
