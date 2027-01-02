import { LawDetail } from '@/components/laws/LawDetail';
import type { LawDetailHead } from '@/components/skeletons/LawDetailSkeleton';
import { Metadata } from 'next';
import { headers } from 'next/headers';
import { notFound } from 'next/navigation';
import { INTERNAL_API_URL } from '@/lib/config';
import { lookupLawHead, type LawHead } from '@/lib/law-heads';
import { clientAddress, readLawText } from '@/lib/law-text';
import { categoryLabel, tierLabel } from '@/lib/law-labels';

const SITE_URL = process.env.NEXT_PUBLIC_SITE_URL || 'https://tezca.mx';

/** The id as the API knows it; a malformed escape is left as it came. */
function decodeLawId(id: string): string {
    try {
        return decodeURIComponent(id);
    } catch {
        return id;
    }
}

/** The page's own address, written as the sitemap writes it. */
function lawUrl(lawId: string): string {
    return `${SITE_URL}/leyes/${encodeURIComponent(lawId)}`;
}

function tierLabelOf(law: LawHead): string {
    return tierLabel(law.tier);
}

/** What the page shows of the law before its text arrives. */
function headOf(law: LawHead): LawDetailHead {
    const labels = [categoryLabel(law.category), tierLabelOf(law), law.state];
    return { name: law.name, labels: labels.filter((label): label is string => Boolean(label)) };
}

/**
 * Build JSON-LD structured data for a law page.
 * Uses schema.org Legislation type for Google Scholar / legal search visibility.
 */
function buildJsonLd(law: LawHead, url: string) {
    const jurisdiction = law.state
        ? `${law.state}, México`
        : 'Estados Unidos Mexicanos';

    return {
        '@context': 'https://schema.org',
        '@type': 'Legislation',
        name: law.name,
        alternateName: law.shortName || undefined,
        legislationType: categoryLabel(law.category) || tierLabelOf(law),
        jurisdiction: {
            '@type': 'AdministrativeArea',
            name: jurisdiction,
        },
        inLanguage: 'es',
        url,
        isPartOf: {
            '@type': 'WebSite',
            name: 'Tezca',
            url: SITE_URL,
        },
        publisher: {
            '@type': 'Organization',
            name: 'Tezca — El Espejo de la Ley',
            url: SITE_URL,
        },
        ...(law.sourceUrl ? { legislationIdentifier: law.sourceUrl } : {}),
        ...(law.status ? { legislationLegalValue: law.status } : {}),
    };
}

/**
 * The head of a law page: its own title, description, canonical address and
 * Open Graph tags.
 *
 * The law comes from the in-memory inventory (`lib/law-heads.ts`), not from a
 * request per page: the per-page request was throttled as one anonymous client
 * and every page rendered «Ley no encontrada» (2026-12-24). Three cases, kept
 * apart on purpose:
 *
 * - found: the law's own head;
 * - missing (the API says 404): the not-found page;
 * - unknown (nothing could be read): the site's title, with this page's own
 *   canonical address. It never says «not found», and it never inherits the
 *   home page as canonical.
 */
export async function generateMetadata({
    params,
}: {
    params: Promise<{ id: string }>
}): Promise<Metadata> {
    const { id } = await params;
    const lawId = decodeLawId(id);
    const canonicalUrl = lawUrl(lawId);
    const alternates = {
        canonical: canonicalUrl,
        languages: {
            'es': canonicalUrl,
            'en': `${canonicalUrl}?lang=en`,
            'x-default': canonicalUrl,
        },
    };

    const lookup = await lookupLawHead(INTERNAL_API_URL, lawId);
    if (lookup.kind === 'missing') notFound();

    if (lookup.kind === 'unknown') {
        return {
            // Declared here, or the page would take the catalogue's title.
            title: 'Tezca — El Espejo de la Ley',
            alternates,
            openGraph: {
                title: 'Tezca — El Espejo de la Ley',
                description: 'Legislación mexicana digitalizada y accesible',
                type: 'article',
                url: canonicalUrl,
                siteName: 'Tezca',
            },
        };
    }

    const law = lookup.law;
    // Words, not the API's keys: the description is what a search result prints.
    const category = categoryLabel(law.category);
    const description = `${law.name} — ${tierLabelOf(law)}${category ? ` · ${category}` : ''}. Texto completo en formato digital.`;

    return {
        title: `${law.name} — Tezca`,
        description,
        alternates,
        openGraph: {
            title: law.name,
            description,
            type: 'article',
            url: canonicalUrl,
            siteName: 'Tezca',
        },
        twitter: {
            card: 'summary_large_image',
            title: law.name,
            description,
        },
    };
}

export default async function LawDetailPage({
    params
}: {
    params: Promise<{ id: string }>
}) {
    const { id } = await params;
    const lawId = decodeLawId(id);

    const lookup = await lookupLawHead(INTERNAL_API_URL, lawId);
    if (lookup.kind === 'missing') notFound();

    // The law's text, read on the visitor's behalf so the page carries it as
    // served (`lib/law-text.ts`). When it cannot be read the page is served
    // with the law's name alone and the browser asks for the text.
    const requestHeaders = await headers();
    const read = await readLawText(
        INTERNAL_API_URL,
        lawId,
        clientAddress((name) => requestHeaders.get(name)),
    );

    return (
        <>
            {lookup.kind === 'found' && (
                <script
                    type="application/ld+json"
                    // `<` is escaped so a law's name can never close the script element.
                    dangerouslySetInnerHTML={{
                        __html: JSON.stringify(buildJsonLd(lookup.law, lawUrl(lawId))).replace(/</g, '\\u003c'),
                    }}
                />
            )}
            <LawDetail
                key={lawId}
                lawId={lawId}
                head={lookup.kind === 'found' ? headOf(lookup.law) : undefined}
                served={read.kind === 'found' ? read.text : undefined}
            />
        </>
    );
}
