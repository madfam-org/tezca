import type { Lang } from '@/lib/lang';

/** The seconds to wait, when an error says the reader used up their requests. */
export function waitAfter(error: unknown): number | null {
    const { status, retryAfter } = (error ?? {}) as { status?: number; retryAfter?: number };
    return status === 429 ? retryAfter ?? 300 : null;
}

function waitText(seconds: number, secondsUnit: string): string {
    return seconds < 60 ? `${Math.max(1, Math.ceil(seconds))} ${secondsUnit}` : `${Math.ceil(seconds / 60)} min`;
}

/** Shown in Spanish on the Náhuatl pages: no speaker has checked a version. */
export function limitMessage(seconds: number, lang: Lang): string {
    return lang === 'en'
        ? `You reached the request limit. You can continue in ${waitText(seconds, 'sec')}.`
        : `Llegaste al límite de consultas. Podrás seguir en ${waitText(seconds, 'seg')}.`;
}
