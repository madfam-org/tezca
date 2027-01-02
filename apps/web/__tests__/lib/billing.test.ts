import { describe, it, expect, vi, beforeEach, afterEach } from 'vitest';

describe('billing', () => {
    const originalEnv = process.env;

    beforeEach(() => {
        vi.resetModules();
    });

    afterEach(() => {
        process.env = originalEnv;
    });

    it('getCheckoutUrl builds a URL with plan and product params', async () => {
        const { getCheckoutUrl } = await import('@/lib/billing');
        const url = getCheckoutUrl('academic');
        expect(url).toContain('plan=tezca_academic');
        expect(url).toContain('product=tezca');
    });

    it('brings the buyer back to the page that shows their plan', async () => {
        delete process.env.NEXT_PUBLIC_SITE_URL;
        const { getCheckoutUrl } = await import('@/lib/billing');
        const url = new URL(getCheckoutUrl('essentials'));
        expect(url.searchParams.get('return_url')).toBe('https://tezca.mx/cuenta/billing');
    });

    it('says nothing about the person: checkout knows the buyer from their sign-in', async () => {
        const { getCheckoutUrl } = await import('@/lib/billing');
        const url = new URL(getCheckoutUrl('essentials'));
        expect([...url.searchParams.keys()].sort()).toEqual(['plan', 'product', 'return_url']);
    });

    it('hasPaidAccess returns true for paid tiers', async () => {
        const { hasPaidAccess } = await import('@/lib/billing');
        expect(hasPaidAccess('essentials')).toBe(true);
        expect(hasPaidAccess('academic')).toBe(true);
        expect(hasPaidAccess('institutional')).toBe(true);
        expect(hasPaidAccess('madfam')).toBe(true);
    });

    it('hasPaidAccess returns false for non-paid tiers', async () => {
        const { hasPaidAccess } = await import('@/lib/billing');
        expect(hasPaidAccess('anon')).toBe(false);
        expect(hasPaidAccess('free_member')).toBe(false);
        expect(hasPaidAccess('community')).toBe(false);
        expect(hasPaidAccess(null)).toBe(false);
    });

    it('defaults to the live app.dhan.am checkout host (not the dead dhanam.madfam.io)', async () => {
        delete process.env.NEXT_PUBLIC_DHANAM_CHECKOUT_URL;
        const { getCheckoutUrl } = await import('@/lib/billing');
        const url = getCheckoutUrl('academic');
        expect(url.startsWith('https://app.dhan.am/checkout')).toBe(true);
        expect(url).not.toContain('dhanam.madfam.io');
    });

    it('honors NEXT_PUBLIC_DHANAM_CHECKOUT_URL override', async () => {
        process.env.NEXT_PUBLIC_DHANAM_CHECKOUT_URL = 'https://example.test/co';
        const { getCheckoutUrl } = await import('@/lib/billing');
        expect(getCheckoutUrl('essentials')).toContain('https://example.test/co?');
    });
});
