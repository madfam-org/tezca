import type { Metadata } from 'next';

export const metadata: Metadata = {
    alternates: { canonical: '/privacidad' },
};

export default function PrivacidadLayout({ children }: { children: React.ReactNode }) {
    return children;
}
