import { calendarYear, formatCalendarDate, isDatedByReform } from '@/lib/calendar-date';

/** What a citation says of the law it is taken from. */
export interface CitedLaw {
    tier?: string;
    law_type?: string;
    status?: string;
    source_url?: string | null;
    version?: {
        publication_date: string | null;
        dof_url?: string | null;
        change_summary?: string | null;
    };
}

/** The states the site shows. Any other value says nothing about the law. */
const STATUSES = ['vigente', 'abrogada', 'derogada'];
const LEVELS: Record<string, string> = { federal: 'Federal', state: 'Estatal', municipal: 'Municipal' };

/** «27 de noviembre de 2026»: a citation is in Spanish in every language of the site, as the law is. */
const spanishDay = (day: string | null | undefined) => formatCalendarDate(day, 'es-MX', { dateStyle: 'long' });
const today = () => new Date().toLocaleDateString('es-MX', { dateStyle: 'long' });
const articleNumber = (articleId: string) => articleId.replace(/^Art[ií]culo\s*/i, '');
const statusOf = (law: CitedLaw) => STATUSES.find((status) => status === law.status);

/** Ruling TZS-6: a citation says that the text is not official, its date, and whether the law is in force. */
export function buildCitationText(articleId: string, lawId: string, lawName: string, law: CitedLaw): string {
    const day = spanishDay(law.version?.publication_date);
    const dated = day && `${law.version && isDatedByReform(law.version) ? 'última reforma' : 'publicación'} ${day}`;
    const cited = [`Art. ${articleNumber(articleId)}`, lawName, dated, statusOf(law)].filter(Boolean).join(', ');
    return `${cited}. Texto no oficial, tezca.mx/leyes/${encodeURIComponent(lawId)}, consultado el ${today()}.`;
}

export function buildBibtexCitation(articleId: string, lawId: string, lawName: string, law: CitedLaw): string {
    const number = articleNumber(articleId);
    const key = `${lawId.replace(/[^a-zA-Z0-9]/g, '_')}_art${number}`;
    const year = calendarYear(law.version?.publication_date);
    const level = LEVELS[law.tier ?? ''];
    const source = law.version?.dof_url || law.source_url || 'no registrada';
    const fields = [
        `title = {Art. ${number}, ${lawName}}`,
        // The federal Congress writes federal laws: not regulations, and no law of a state or a municipality.
        law.tier === 'federal' && law.law_type === 'legislative' && 'author = {{Congreso de la Unión}}',
        year && `year = {${year}}`,
        level && `howpublished = {${level}}`,
        `note = {Texto no oficial. Fuente: ${source}. Estado: ${statusOf(law) ?? 'sin dato'}. `
            + `Disponible en https://tezca.mx/leyes/${encodeURIComponent(lawId)}, consultado el ${today()}.}`,
    ].filter(Boolean);
    return `@misc{${key},\n${fields.map((field) => `  ${field},\n`).join('')}}`;
}
