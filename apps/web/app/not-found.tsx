import type { Metadata } from 'next';
import { NotFoundContent } from '@/components/NotFoundContent';

/**
 * The page for an address that names nothing, a law that does not exist among
 * them (`middleware.ts` sends those here with HTTP 404).
 *
 * It has a head of its own. Before 2026-12-24 it inherited the site's title
 * and, from the root layout, the home page as canonical address, so a law that
 * did not exist told a crawler it was a copy of the home page. It declares no
 * canonical address at all: an address that names nothing has none.
 */
export const metadata: Metadata = {
    title: 'Página no encontrada — Tezca',
    description: 'La página que buscas no existe o fue movida.',
    robots: { index: false, follow: true },
};

export default function NotFound() {
    return <NotFoundContent />;
}
