import type { Metadata } from 'next';

/** The page is a client component, so its title is declared here. */
export const metadata: Metadata = {
    title: 'Contacto de experto — Tezca',
};

export default function ContactoLayout({ children }: { children: React.ReactNode }) {
    return children;
}
