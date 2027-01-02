'use client';

import { useEffect, useState } from 'react';
import { Button } from '@tezca/ui';
import { useLang, LOCALE_MAP } from '@/components/providers/LanguageContext';

const content = {
    es: {
        title: 'Tezca no hizo esta búsqueda: llegaste al límite de consultas.',
        wait: (time: string) => `Podrás buscar de nuevo en ${time}.`,
        search: 'Buscar',
    },
    en: {
        title: 'Tezca did not run this search: you reached the request limit.',
        wait: (time: string) => `You can search again in ${time}.`,
        search: 'Search',
    },
    nah: {
        title: 'Ōtitlāmic in tlatemoliztli.',
        wait: (time: string) => `Mopātia ic ${time}.`,
        search: 'Tlatemoliztli',
    },
};

/** «42 segundos», «3 minutos»: seconds only when less than a minute is left. */
function formatWait(seconds: number, locale: string): string {
    const [value, unit] = seconds < 60 ? [seconds, 'second'] : [Math.ceil(seconds / 60), 'minute'];
    return new Intl.NumberFormat(locale, { style: 'unit', unit, unitDisplay: 'long' }).format(value);
}

interface SearchLimitNoticeProps {
    seconds: number;
    onSearch: () => void;
}

/** In place of the results when the reader's requests ran out: nothing was searched. */
export function SearchLimitNotice({ seconds, onSearch }: SearchLimitNoticeProps) {
    const { lang } = useLang();
    const t = content[lang];
    const [until] = useState(() => Date.now() + seconds * 1000);
    const [left, setLeft] = useState(seconds);

    useEffect(() => {
        const timer = setInterval(() => {
            const now = Math.max(0, Math.ceil((until - Date.now()) / 1000));
            setLeft(now);
            if (now === 0) clearInterval(timer);
        }, 1000);
        return () => clearInterval(timer);
    }, [until]);

    return (
        <div className="py-16 text-center">
            <p className="mx-auto max-w-prose text-balance text-lg text-foreground">{t.title}</p>
            {left > 0 && (
                // A timer is not announced every second, though the results region is live.
                <p role="timer" className="mt-2 text-sm tabular-nums text-muted-foreground">
                    {t.wait(formatWait(left, LOCALE_MAP[lang]))}
                </p>
            )}
            <Button className="mt-6" disabled={left > 0} onClick={onSearch}>
                {t.search}
            </Button>
        </div>
    );
}
