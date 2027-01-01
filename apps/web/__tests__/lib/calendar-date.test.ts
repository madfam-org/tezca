import { describe, expect, it } from 'vitest';
import { calendarYear, formatCalendarDate, isDatedByReform } from '@/lib/calendar-date';
import { useMexicoTime } from '../helpers/mexico-time';

const LONG = { year: 'numeric', month: 'long', day: 'numeric' } as const;

describe('calendar dates on a clock behind Greenwich', () => {
    useMexicoTime();

    it('keeps the day that was sent', () => {
        expect(formatCalendarDate('2024-04-01', 'es-MX', LONG)).toBe('1 de abril de 2024');
        expect(formatCalendarDate('2024-04-01', 'en-US', LONG)).toBe('April 1, 2024');
        expect(formatCalendarDate('2024-04-01', 'es-MX', { dateStyle: 'long' })).toBe('1 de abril de 2024');
    });

    it('keeps the day of a value that carries an hour', () => {
        expect(formatCalendarDate('2024-04-01T00:00:00', 'es-MX', LONG)).toBe('1 de abril de 2024');
        expect(formatCalendarDate('2024-04-01T00:00:00Z', 'es-MX', LONG)).toBe('1 de abril de 2024');
    });

    it('keeps the year of the first of January', () => {
        expect(calendarYear('2027-01-01')).toBe(2027);
    });

    it('has nothing to show without a valid day', () => {
        for (const value of [null, undefined, '', 'sin fecha', '2024-13-45']) {
            expect(formatCalendarDate(value, 'es-MX', LONG)).toBeNull();
            expect(calendarYear(value)).toBeNull();
        }
    });
});

describe('isDatedByReform', () => {
    const note = 'Texto consolidado. Última reforma DOF 01-04-2024.';

    it('is true when the note names the day of the version', () => {
        expect(isDatedByReform({ publication_date: '2024-04-01', change_summary: note })).toBe(true);
        expect(
            isDatedByReform({
                publication_date: '2024-04-01',
                change_summary: `${note} En vigor a partir del 01-01-2025.`,
            }),
        ).toBe(true);
    });

    it('is false for any other version', () => {
        expect(isDatedByReform({ publication_date: '2014-08-11', change_summary: note })).toBe(false);
        expect(isDatedByReform({ publication_date: '2014-08-11', change_summary: null })).toBe(false);
        expect(isDatedByReform({ publication_date: null, change_summary: note })).toBe(false);
        expect(isDatedByReform({ publication_date: '2024-04-01', change_summary: 'Reforma educativa' })).toBe(false);
    });
});
