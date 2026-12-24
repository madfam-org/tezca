import { describe, expect, it } from 'vitest';
import { safeReturnPath, signInUrl } from '@/lib/return-path';

describe('safeReturnPath', () => {
    it.each([
        ['/cuenta/billing', '/cuenta/billing'],
        ['/precios?plan=essentials#comparar', '/precios?plan=essentials#comparar'],
        ['/', '/'],
    ])('keeps a path on this site: %s', (given, expected) => {
        expect(safeReturnPath(given)).toBe(expected);
    });

    it.each([
        null,
        '',
        'cuenta',
        'a-random-state',
        'https://example.test/cuenta',
        '//example.test/cuenta',
        '/\\example.test',
        '/\t/example.test',
        '/.//example.test',
        '/cuenta/..//example.test',
        'javascript:void(0)',
        ' //example.test',
    ])('falls back to the account page for %j', (given) => {
        expect(safeReturnPath(given)).toBe('/cuenta');
    });
});

describe('signInUrl', () => {
    it('carries a path that comes back unchanged', () => {
        const url = new URL(signInUrl('/busqueda?q=ley&page=2'), 'https://site.example.test');
        expect(url.pathname).toBe('/login');
        expect(safeReturnPath(url.searchParams.get('redirect'))).toBe('/busqueda?q=ley&page=2');
    });
});
