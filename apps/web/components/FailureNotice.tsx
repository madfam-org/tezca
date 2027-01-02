'use client';

import { cn } from '@tezca/lib';
import { useLang } from '@/components/providers/LanguageContext';

/** Something that failed, said where it happened. Its text is Spanish on the Náhuatl pages. */
export function FailureNotice({ message, className }: { message: string | null; className?: string }) {
    const { lang } = useLang();
    if (!message) return null;
    return (
        <p role="alert" lang={lang === 'en' ? 'en' : 'es'} className={cn('text-sm text-destructive', className)}>
            {message}
        </p>
    );
}
