/**
 * Calendar dates: the days the API sends as `YYYY-MM-DD` (when a law or a
 * reform was published, when it starts or stops being in force).
 *
 * Such a day has no hour and no time zone. `new Date('2024-04-01')` reads it as
 * midnight in Greenwich, so printing it in the reader's own zone shows the day
 * before anywhere in Mexico. These helpers keep the day that was sent.
 *
 * For a moment in time (`created_at`, `last_verified`) the reader's zone is the
 * right one: use `toLocaleDateString` directly.
 */
const CALENDAR_DATE = /^(\d{4})-(\d{2})-(\d{2})/;

function parseCalendarDate(value: string | null | undefined): Date | null {
    const match = CALENDAR_DATE.exec(value ?? '');
    if (!match) return null;
    const date = new Date(`${match[0]}T00:00:00Z`);
    return Number.isNaN(date.getTime()) ? null : date;
}

/** The day in the reader's language, or null when there is no day to show. */
export function formatCalendarDate(
    value: string | null | undefined,
    locale: string,
    options?: Intl.DateTimeFormatOptions,
): string | null {
    const date = parseCalendarDate(value);
    return date ? date.toLocaleDateString(locale, { ...options, timeZone: 'UTC' }) : null;
}

/** The year of the day, or null when there is no day. */
export function calendarYear(value: string | null | undefined): number | null {
    return parseCalendarDate(value)?.getUTCFullYear() ?? null;
}

/**
 * Whether a version is dated by a reform and not by the law's own publication.
 * The ingest dates a consolidated text by its last reform and says so in
 * `change_summary` («Texto consolidado. Última reforma DOF 01-04-2024.»,
 * `apps/ingestion/db_saver.py`). The note must name the same day.
 */
export function isDatedByReform(version: {
    publication_date?: string | null;
    change_summary?: string | null;
}): boolean {
    const reform = /Última reforma DOF (\d{2})-(\d{2})-(\d{4})/.exec(version.change_summary ?? '');
    return !!reform && version.publication_date?.slice(0, 10) === `${reform[3]}-${reform[2]}-${reform[1]}`;
}
