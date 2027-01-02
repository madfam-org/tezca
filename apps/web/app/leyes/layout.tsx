import type { Metadata } from 'next';

/**
 * The catalogue's title, and its main address whatever its filters. The
 * catalogue is a client component, so it cannot declare them. A law's page
 * always declares its own.
 */
export const metadata: Metadata = {
    alternates: { canonical: '/leyes' },
    title: 'Leyes — Tezca',
};

export default function LeyesLayout({ children }: { children: React.ReactNode }) {
    return children;
}
