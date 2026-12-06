/**
 * Where the MADFAM ecosystem banner may render in this app.
 *
 * Standing rule (2026-12-06): the banner never shows inside the app. That means
 * no account, admin or welcome page, no sign-in, and no screen where a visitor
 * uses the product itself (search, laws, states, categories, comparison, graph,
 * case law, favourites, the contribution forms). It may show only on the landing
 * paths listed here, and a path that is not listed renders none (default-deny),
 * so a new route is banner-free until someone adds it on purpose.
 *
 * `__tests__/lib/ecosystem-banner-surfaces.test.ts` pins this list: adding a
 * path here fails CI until the test is changed too, and an app path can never
 * be added.
 */
export const ECOSYSTEM_BANNER_LANDING_PATHS: readonly string[] = [
  '/',
  '/acerca-de',
  '/cobertura',
  '/contribuir',
  '/convocatoria',
  '/desarrolladores',
  '/precios',
];

export function isEcosystemBannerSurface(pathname: string | null | undefined): boolean {
  if (!pathname) return false;
  const path = pathname.length > 1 ? pathname.replace(/\/+$/, '') : pathname;
  return ECOSYSTEM_BANNER_LANDING_PATHS.includes(path);
}
