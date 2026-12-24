import type { Metadata } from 'next';
import { Hero } from '@/components/Hero';
import { JurisdictionCards } from '@/components/JurisdictionCards';
import { DashboardStatsGrid, RecentLawsList } from '@/components/DashboardStats';
import { PopularLaws } from '@/components/PopularLaws';
import { DynamicFeatures } from '@/components/DynamicFeatures';
import { ConversionBanner } from '@/components/ConversionBanner';
import { InterestGate } from '@/components/InterestGate';
import { DisclaimerBanner } from '@/components/DisclaimerBanner';
import { RecentlyViewed } from '@/components/RecentlyViewed';
import { FeaturedLaws } from '@/components/FeaturedLaws';
import { QuickLinks } from '@/components/QuickLinks';
import { HomeHeadings } from '@/components/HomeHeadings';
import { OG_CARD } from '@/lib/og-card';

const SITE_URL = process.env.NEXT_PUBLIC_SITE_URL || 'https://tezca.mx';

/**
 * The home page's own canonical address and `og:url`. They live here and not in
 * the root layout, which every other page inherits from (see `app/layout.tsx`).
 * The rest of the home page's head is the layout's.
 */
export const metadata: Metadata = {
  alternates: {
    canonical: SITE_URL,
    languages: {
      'es': SITE_URL,
      'en': `${SITE_URL}?lang=en`,
      'x-default': SITE_URL,
    },
  },
  openGraph: {
    title: 'Tezca — El Espejo de la Ley',
    description: 'Plataforma de legislación mexicana abierta. 30,000+ leyes federales, estatales y municipales con búsqueda avanzada.',
    type: 'website',
    siteName: 'Tezca by MADFAM',
    url: SITE_URL,
    images: [OG_CARD],
  },
  twitter: {
    card: 'summary_large_image',
    title: 'Tezca — El Espejo de la Ley',
    description: 'Plataforma de legislación mexicana abierta. 30,000+ leyes federales, estatales y municipales con búsqueda avanzada.',
    images: [OG_CARD],
  },
};

function HomeJsonLd() {
  const webSiteSchema = {
    '@context': 'https://schema.org',
    '@type': 'WebSite',
    name: 'Tezca',
    alternateName: 'El Espejo de la Ley',
    url: SITE_URL,
    inLanguage: ['es', 'en'],
    potentialAction: {
      '@type': 'SearchAction',
      target: {
        '@type': 'EntryPoint',
        urlTemplate: `${SITE_URL}/busqueda?q={search_term_string}`,
      },
      'query-input': 'required name=search_term_string',
    },
  };

  const organizationSchema = {
    '@context': 'https://schema.org',
    '@type': 'Organization',
    name: 'Tezca',
    url: SITE_URL,
    description: 'Plataforma de legislación mexicana abierta / Open Mexican law platform',
    areaServed: {
      '@type': 'Country',
      name: 'Mexico',
    },
  };

  return (
    <>
      <script
        type="application/ld+json"
        dangerouslySetInnerHTML={{ __html: JSON.stringify(webSiteSchema) }}
      />
      <script
        type="application/ld+json"
        dangerouslySetInnerHTML={{ __html: JSON.stringify(organizationSchema) }}
      />
    </>
  );
}

export default function HomePage() {
  return (
    <div className="min-h-screen bg-background overflow-x-hidden">
      <HomeJsonLd />
      <DisclaimerBanner />
      <Hero />

      <div className="container mx-auto px-4 sm:px-6 -mt-10 relative z-10">
        <DashboardStatsGrid />
      </div>

      <div className="container mx-auto px-4 sm:px-6 py-12 sm:py-16 space-y-12 sm:space-y-16">
        <RecentlyViewed />

        {/* Quick links to major browse paths */}
        <QuickLinks />

        <div className="grid gap-6 sm:gap-8 lg:grid-cols-3">
          <div className="lg:col-span-2 space-y-10 sm:space-y-12">
            <section>
              <HomeHeadings />
              <JurisdictionCards />
            </section>

            <FeaturedLaws />

            <section>
              <PopularLaws />
            </section>
          </div>

          <aside>
            <RecentLawsList />
          </aside>
        </div>

        {/* Features section - dynamically populated from API */}
        <DynamicFeatures />

        <InterestGate
          variant="card"
          featureKey="platform_access"
          sourcePage="homepage"
          showUseCase
          benefits={[
            'Acceso anticipado a funciones premium',
            'Búsqueda semántica con IA',
            'Exportaciones avanzadas',
          ]}
        />

        <ConversionBanner />
      </div>
    </div>
  );
}
