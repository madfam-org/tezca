'use client';

import { useEffect, useState } from 'react';
import { usePathname } from 'next/navigation';
import { EcosystemBanner, type EcosystemPlatform } from '@madfam/ecosystem-banner';

import { ECOSYSTEM_BANNER_PLATFORMS, tagEcosystemPlatforms } from '@/lib/ecosystem-banner-platforms';
import { isEcosystemBannerSurface } from '@/lib/ecosystem-banner-surfaces';

/**
 * The only mount of the ecosystem banner. It renders on the landing paths in
 * `lib/ecosystem-banner-surfaces.ts` and nowhere else: never on an account,
 * admin or sign-in page, or on a screen where the product is in use.
 */
export function EcosystemBannerClient() {
  const pathname = usePathname();
  const [platforms, setPlatforms] =
    useState<readonly EcosystemPlatform[]>(ECOSYSTEM_BANNER_PLATFORMS);

  // UTM tags need the page host, so they are applied after mount; the server
  // render (and the banner, which renders nothing before mount) is unchanged.
  useEffect(() => {
    setPlatforms(tagEcosystemPlatforms(ECOSYSTEM_BANNER_PLATFORMS, window.location.hostname));
  }, []);

  if (!isEcosystemBannerSurface(pathname)) return null;
  return (
    <>
      {/* Room for the fixed banner, so it never covers the end of the page. */}
      <div aria-hidden="true" className="h-8" />
      <EcosystemBanner testId="ecosystem-banner" platforms={platforms} />
    </>
  );
}
