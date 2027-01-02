/**
 * Dhanam billing integration for Tezca.
 *
 * Provides checkout URL generation for tier upgrades.
 * Uses direct URL construction (no SDK dependency needed for this minimal use case).
 */

// Dhanam is served on the dhan.am apex (app.dhan.am for the customer-facing
// checkout, api.dhan.am for the API). The legacy `dhanam.madfam.io` host was
// never routed and does not resolve, so the previous default silently produced
// a dead checkout link. Keep this in sync with the checkout host in
// `lib/dhanam-catalog.ts` (which uses api.dhan.am).
const DHANAM_CHECKOUT_URL =
  process.env.NEXT_PUBLIC_DHANAM_CHECKOUT_URL || 'https://app.dhan.am/checkout';

/**
 * Where a subscriber changes or cancels a plan: Dhanam's own billing page. It
 * asks for sign-in and knows the person from that session, so the link carries
 * no user id.
 */
export const MANAGE_PLAN_URL = 'https://app.dhan.am/billing';

export type TezaTier = 'anon' | 'free_member' | 'community' | 'essentials' | 'academic' | 'institutional' | 'madfam' | null;

/** Dhanam sends the buyer back here, paid or not. The page reads the plan again. */
const RETURN_URL = `${process.env.NEXT_PUBLIC_SITE_URL || 'https://tezca.mx'}/cuenta/billing`;

/**
 * Build a checkout URL for upgrading to a Tezca tier via Dhanam. Like the page
 * above, checkout knows the buyer from their own sign-in, so no user id.
 */
export function getCheckoutUrl(
  plan: 'essentials' | 'academic' | 'institutional' | 'madfam' = 'academic',
): string {
  const params = new URLSearchParams({
    plan: `tezca_${plan}`,
    product: 'tezca',
    return_url: RETURN_URL,
  });
  return `${DHANAM_CHECKOUT_URL}?${params.toString()}`;
}

/**
 * Check if a tier has paid access (essentials+).
 */
export function hasPaidAccess(tier: TezaTier): boolean {
  return tier === 'essentials' || tier === 'academic' || tier === 'institutional' || tier === 'madfam';
}
