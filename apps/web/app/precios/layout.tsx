import type { Metadata } from 'next';
import { OG_CARD } from '@/lib/og-card';

export const metadata: Metadata = {
    alternates: { canonical: '/precios' },
    title: 'Planes y Precios — Tezca',
    description: 'Los planes de Tezca y lo que incluye cada uno.',
    openGraph: {
        title: 'Planes y Precios — Tezca',
        description: 'Los planes de Tezca y lo que incluye cada uno.',
        type: 'website',
        siteName: 'Tezca',
        images: [OG_CARD],
    },
};

export default function PreciosLayout({ children }: { children: React.ReactNode }) {
    return children;
}
