import { afterAll, beforeAll, expect } from 'vitest';

/**
 * Runs a test file on Mexico City's clock. CI runs on UTC, where a day read as
 * midnight in Greenwich and printed in the local zone looks right.
 */
export function useMexicoTime(): void {
    const before = process.env.TZ;
    beforeAll(() => {
        process.env.TZ = 'America/Mexico_City';
        expect(new Date('2024-04-01').getDate()).toBe(31);
    });
    afterAll(() => {
        if (before === undefined) delete process.env.TZ;
        else process.env.TZ = before;
    });
}
