'use client';

import type { Ref } from 'react';
import { Button } from '@tezca/ui';
import { ChevronsUpDown, Loader2 } from 'lucide-react';
import { useLang } from '@/components/providers/LanguageContext';
import type { LaterPage } from '@/lib/law-pages';
import { ARTICLE_WORDS, articleRange } from './article-label';

const content = {
    es: {
        show: (first: string, last: string) => `Mostrar los artículos ${first} a ${last}`,
        loading: (first: string, last: string) => `Cargando los artículos ${first} a ${last}`,
        failed: 'No se pudieron cargar estos artículos. Espera un minuto e intenta de nuevo.',
    },
    en: {
        show: (first: string, last: string) => `Show articles ${first} to ${last}`,
        loading: (first: string, last: string) => `Loading articles ${first} to ${last}`,
        failed: 'These articles could not be loaded. Wait a minute and try again.',
    },
    nah: {
        show: (first: string, last: string) => `Xicnextia tlanahuatilli ${first} – ${last}`,
        loading: (first: string, last: string) => `Motēmoa tlanahuatilli ${first} – ${last}`,
        failed: 'Ahmo huelītic in tlanahuatilli. Xicyēyeco oc cēppa.',
    },
};

interface FoldedArticlesProps {
    /** The ids of the articles it stands for, in the order of the law. */
    ids: string[];
    state: Exclude<LaterPage['state'], 'shown'>;
    onShow: () => void;
    ref?: Ref<HTMLDivElement>;
}

/** A run of a long law's articles that is not loaded, in its place among the others, and the button that shows it. */
export function FoldedArticles({ ids, state, onShow, ref }: FoldedArticlesProps) {
    const { lang } = useLang();
    const t = content[lang];
    const [first, last] = articleRange(ids, ARTICLE_WORDS[lang]);
    const loading = state === 'loading';

    return (
        <div
            ref={ref}
            className="scroll-mt-24 flex flex-col items-center gap-3 rounded-lg border border-dashed p-4 sm:p-6 text-center"
        >
            {state === 'failed' && (
                <p role="alert" className="text-sm text-destructive">{t.failed}</p>
            )}
            <Button
                variant="outline"
                className="h-auto min-h-9 max-w-full whitespace-normal"
                onClick={onShow}
                disabled={loading}
                aria-busy={loading}
            >
                {loading
                    ? <Loader2 className="animate-spin" aria-hidden="true" />
                    : <ChevronsUpDown aria-hidden="true" />}
                {loading ? t.loading(first, last) : t.show(first, last)}
            </Button>
        </div>
    );
}
