'use client';

import { AlertTriangle } from 'lucide-react';
import { Badge } from '@tezca/ui';
import { useLang } from '@/components/providers/LanguageContext';

const content = {
    es: { abrogada: 'Abrogada', derogada: 'Derogada' },
    en: { abrogada: 'Repealed', derogada: 'Abrogated' },
    nah: { abrogada: 'Ōmopōuh', derogada: 'Ōmocuep' },
};

/** Says that a law is no longer in force. Nothing for any other status. */
export function LawStatusBadge({ status }: { status?: string | null }) {
    const { lang } = useLang();
    if (status !== 'abrogada' && status !== 'derogada') return null;
    return (
        <Badge
            variant="secondary"
            className="text-xs gap-1 bg-warning-50 text-warning-700 hover:bg-warning-50 dark:bg-warning-500/10 dark:text-warning-500"
        >
            <AlertTriangle aria-hidden="true" className="h-3 w-3" />
            {content[lang][status]}
        </Badge>
    );
}
