import type { Metadata } from 'next';

export const metadata: Metadata = {
    alternates: { canonical: '/favoritos' },
    title: 'Favoritos — Tezca',
    description: 'Tus leyes guardadas en Tezca. Accede rápidamente a la legislación que consultas con frecuencia.',
};

export default function FavoritosLayout({ children }: { children: React.ReactNode }) {
    return children;
}
