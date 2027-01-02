'use client';

import { useEffect, useState } from 'react';
import { api } from '@/lib/api';
import type { DashboardStats } from '@tezca/lib';
import { useLang, LOCALE_MAP } from '@/components/providers/LanguageContext';

const content = {
    es: {
        withTextTitle: 'Leyes con texto',
        withTextDesc: (federal: string, state: string, municipal: string) =>
            `Federales: ${federal}. Estatales: ${state}. Municipales: ${municipal}.`,
        onRecord: (count: string) => `${count} leyes registradas`,
        searchTitle: 'Búsqueda Completa',
        searchDesc: (n: string) => `${n} artículos indexados con búsqueda de texto completo`,
        statesTitle: '32 Estados Cubiertos',
        statesDesc: 'Legislación de todas las entidades federativas del país',
    },
    en: {
        withTextTitle: 'Laws with text',
        withTextDesc: (federal: string, state: string, municipal: string) =>
            `Federal: ${federal}. State: ${state}. Municipal: ${municipal}.`,
        onRecord: (count: string) => `${count} laws on record`,
        searchTitle: 'Full-Text Search',
        searchDesc: (n: string) => `${n} articles indexed with full-text search`,
        statesTitle: '32 States Covered',
        statesDesc: 'Legislation from all states in the country',
    },
    nah: {
        searchTitle: 'Mochi Tlahcuilōlli Tlatemoliztli',
        searchDesc: (n: string) => `${n} tlanahuatilli tlatemoliztli`,
        statesTitle: '32 Altepetl',
        statesDesc: 'Tenahuatilli mochi altepetl in tlālticpac',
    },
};

export function DynamicFeatures() {
    const { lang } = useLang();
    const t = content[lang];
    const locale = LOCALE_MAP[lang];
    const [stats, setStats] = useState<DashboardStats | null>(null);
    const [loading, setLoading] = useState(true);

    useEffect(() => {
        api.getStats()
            .then(setStats)
            .catch(console.error)
            .finally(() => setLoading(false));
    }, []);

    if (loading) {
        return (
            <div className="rounded-2xl border border-border bg-muted/30 p-6 sm:p-8 md:p-12">
                <div className="grid gap-6 sm:gap-8 sm:grid-cols-2 md:grid-cols-3">
                    {[0, 1, 2].map((i) => (
                        <div key={i} className="text-center animate-pulse">
                            <div className="mb-3 sm:mb-4 h-10 w-10 rounded-full bg-muted mx-auto" />
                            <div className="h-5 bg-muted rounded w-3/4 mx-auto mb-2" />
                            <div className="h-4 bg-muted rounded w-full mx-auto" />
                        </div>
                    ))}
                </div>
            </div>
        );
    }

    // No speaker has checked these words in Náhuatl, so that page shows the Spanish.
    const size = lang === 'en' ? content.en : content.es;
    const sizeLang = lang === 'nah' ? 'es' : undefined;
    const count = (n: number) => n.toLocaleString(locale);

    return (
        <div className="rounded-2xl border border-border bg-muted/30 p-6 sm:p-8 md:p-12">
            <div className="grid gap-6 sm:gap-8 sm:grid-cols-2 md:grid-cols-3">
                {stats?.with_text ? (
                    <Feature
                        icon="✨"
                        lang={sizeLang}
                        title={size.withTextTitle}
                        description={size.withTextDesc(
                            count(stats.with_text.federal),
                            count(stats.with_text.state),
                            count(stats.with_text.municipal),
                        )}
                    />
                ) : stats ? (
                    <Feature icon="✨" lang={sizeLang} title={size.onRecord(count(stats.total_laws))} description={null} />
                ) : null}
                <Feature
                    icon="🔍"
                    title={t.searchTitle}
                    description={stats?.total_articles != null ? t.searchDesc(stats.total_articles.toLocaleString(locale)) : null}
                />
                <Feature
                    icon="🏛️"
                    title={t.statesTitle}
                    description={t.statesDesc}
                />
            </div>
        </div>
    );
}

/** Without a description when its figure could not be read: a zero would be false. */
function Feature({ icon, title, description, lang }: { icon: string; title: string; description: string | null; lang?: string }) {
    return (
        <div lang={lang} className="text-center">
            <div className="mb-3 sm:mb-4 text-3xl sm:text-4xl">{icon}</div>
            <h3 className="font-display text-base sm:text-lg font-bold text-foreground mb-1 sm:mb-2">{title}</h3>
            {description && <p className="text-sm text-muted-foreground">{description}</p>}
        </div>
    );
}
