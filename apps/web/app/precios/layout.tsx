import type { Metadata } from 'next';
import { OG_CARD } from '@/lib/og-card';

export const metadata: Metadata = {
    alternates: { canonical: '/precios' },
    title: 'Planes y Precios — Tezca',
    description: 'Elige el plan ideal para acceder a la legislación mexicana.',
    openGraph: {
        title: 'Planes y Precios — Tezca',
        description: 'Accede a 30,000+ leyes mexicanas con el plan ideal para ti.',
        type: 'website',
        siteName: 'Tezca',
        images: [OG_CARD],
    },
};

export default function PreciosLayout({ children }: { children: React.ReactNode }) {
    return children;
}
