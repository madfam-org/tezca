import type { Metadata } from 'next';

/** The page is a client component, so its title is declared here. */
export const metadata: Metadata = {
    title: 'Enviar datos — Tezca',
};

export default function EnviarDatosLayout({ children }: { children: React.ReactNode }) {
    return children;
}
