import { describe, expect, it } from 'vitest';
import { limitMessage, waitAfter } from '@/lib/request-limit';

describe('the request limit', () => {
    it('is read from the answer, with five minutes when it gives no time', () => {
        expect(waitAfter({ status: 429, retryAfter: 42 })).toBe(42);
        expect(waitAfter({ status: 429 })).toBe(300);
        expect([waitAfter({ status: 404 }), waitAfter(new Error('x')), waitAfter(null)]).toEqual([null, null, null]);
    });

    it.each([
        [42, '42 seg', '42 sec'],
        [0, '1 seg', '1 sec'],
        [60, '1 min', '1 min'],
        [61, '2 min', '2 min'],
        [3600, '60 min', '60 min'],
    ])('never promises less than the %i seconds left', (seconds, es, en) => {
        expect(limitMessage(seconds, 'es')).toBe(`Llegaste al límite de consultas. Podrás seguir en ${es}.`);
        expect(limitMessage(seconds, 'nah')).toBe(limitMessage(seconds, 'es'));
        expect(limitMessage(seconds, 'en')).toBe(`You reached the request limit. You can continue in ${en}.`);
    });
});
