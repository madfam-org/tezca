import type { Metadata } from 'next';

/** The page is a client component, so its title is declared here. */
export const metadata: Metadata = {
    title: 'Jurisprudencia — Tezca',
};

export default function JurisprudenciaLayout({ children }: { children: React.ReactNode }) {
    return children;
}
