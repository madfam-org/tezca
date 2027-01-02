import type { Metadata } from 'next';

/**
 * The leading underscore of this folder keeps it out of the routes: Tezca holds
 * no court rulings yet, so /jurisprudencia answers 404. Once rulings are loaded,
 * rename the folder to `jurisprudencia` and the page is back.
 *
 * The page is a client component, so its title is declared here.
 */
export const metadata: Metadata = {
    title: 'Jurisprudencia — Tezca',
};

export default function JurisprudenciaLayout({ children }: { children: React.ReactNode }) {
    return children;
}
