import type { Metadata } from 'next';

/**
 * The catalogue's main address, whatever its filters. The catalogue is a client
 * component, so it cannot declare one. A law's page always declares its own.
 */
export const metadata: Metadata = {
    alternates: { canonical: '/leyes' },
};

export default function LeyesLayout({ children }: { children: React.ReactNode }) {
    return children;
}
