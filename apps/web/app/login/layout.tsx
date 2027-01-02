import type { Metadata } from 'next';

/** The page is a client component, so its title is declared here. */
export const metadata: Metadata = {
    title: 'Iniciar sesión — Tezca',
};

export default function LoginLayout({ children }: { children: React.ReactNode }) {
    return children;
}
