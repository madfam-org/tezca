import type { Metadata } from 'next';
import { JsonLd } from '@/components/JsonLd';
import { OG_CARD } from '@/lib/og-card';

export const metadata: Metadata = {
    alternates: { canonical: '/busqueda' },
    title: 'Buscar Leyes — Tezca',
    description: 'Busca entre 11,900+ leyes mexicanas federales, estatales y municipales. Resultados con texto resaltado y filtros por jurisdicción, categoría y estado.',
    openGraph: {
        title: 'Buscador de Legislación Mexicana — Tezca',
        description: 'Búsqueda avanzada en el marco jurídico mexicano digitalizado.',
        type: 'website',
        siteName: 'Tezca',
        images: [OG_CARD],
    },
};

const siteUrl = process.env.NEXT_PUBLIC_SITE_URL || 'https://tezca.mx';

export default function SearchLayout({ children }: { children: React.ReactNode }) {
    return (
        <>
            <JsonLd data={{
                '@context': 'https://schema.org',
                '@type': 'BreadcrumbList',
                itemListElement: [
                    { '@type': 'ListItem', position: 1, name: 'Inicio', item: `${siteUrl}/` },
                    { '@type': 'ListItem', position: 2, name: 'Busqueda', item: `${siteUrl}/busqueda` },
                ],
            }} />
            {children}
        </>
    );
}
