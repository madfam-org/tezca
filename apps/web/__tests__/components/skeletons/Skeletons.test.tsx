/**
 * Skeleton components are pure presentational placeholders that render
 * during loading states. Tests verify they render without crashing and
 * use the expected animate-pulse class for the loading shimmer.
 */

import { render } from '@testing-library/react';
import { describe, expect, it } from 'vitest';

import { DashboardSkeleton } from '@/components/skeletons/DashboardSkeleton';
import { LawDetailSkeleton } from '@/components/skeletons/LawDetailSkeleton';
import { SearchResultsSkeleton } from '@/components/skeletons/SearchResultsSkeleton';

describe('DashboardSkeleton', () => {
    it('renders 4 metric placeholders', () => {
        const { container } = render(<DashboardSkeleton />);
        const cards = container.querySelectorAll('.h-24.rounded-xl.bg-muted');
        expect(cards).toHaveLength(4);
    });

    it('uses animate-pulse for the loading shimmer', () => {
        const { container } = render(<DashboardSkeleton />);
        expect(container.firstChild).toHaveClass('animate-pulse');
    });
});

describe('SearchResultsSkeleton', () => {
    it('renders 5 result placeholders', () => {
        const { container } = render(<SearchResultsSkeleton />);
        const cards = container.querySelectorAll('.rounded-lg.border.bg-card');
        expect(cards).toHaveLength(5);
    });

    it('uses animate-pulse', () => {
        const { container } = render(<SearchResultsSkeleton />);
        expect(container.firstChild).toHaveClass('animate-pulse');
    });
});

describe('LawDetailSkeleton', () => {
    it('renders 4 article placeholders + a TOC sidebar', () => {
        const { container } = render(<LawDetailSkeleton />);
        // 4 article cards in <main>
        const articles = container.querySelectorAll('main .bg-card.border.rounded-lg');
        expect(articles).toHaveLength(4);
        // 8 TOC line widths in <aside>
        const tocLines = container.querySelectorAll('aside .h-4.rounded.bg-muted');
        expect(tocLines).toHaveLength(8);
    });

    it('uses animate-pulse', () => {
        const { container } = render(<LawDetailSkeleton />);
        expect(container.firstChild).toHaveClass('animate-pulse');
    });

    it('shows the law\'s text in place of the article placeholders', () => {
        const head = { name: 'Ley de prueba', labels: ['Fiscal'] };
        const { container } = render(
            <LawDetailSkeleton head={head} text={<p data-testid="texto">Artículo 1. Texto de la ley.</p>} />,
        );
        expect(container.querySelector('main')).toHaveTextContent('Artículo 1. Texto de la ley.');
        // No article placeholder is left; the table of contents is still one, and only it pulses.
        expect(container.querySelectorAll('main .h-5.w-32.rounded.bg-muted')).toHaveLength(0);
        expect(container.querySelector('aside')).toHaveClass('animate-pulse');
        expect(container.querySelector('main')?.closest('.animate-pulse')).toBeNull();
    });

    it('promises nothing more when nothing more is coming', () => {
        const head = { name: 'Ley de prueba', labels: ['Fiscal'] };
        const { container } = render(
            <LawDetailSkeleton head={head} text={<p>Texto de la ley.</p>} pending={false} />,
        );
        expect(container.querySelector('aside')).toBeNull();
        expect(container.querySelector('.animate-pulse')).toBeNull();
        expect(container.querySelector('main')).toHaveTextContent('Texto de la ley.');
    });

    it('shows the law it is loading when the server knows it', () => {
        const head = { name: 'Ley de prueba', labels: ['Fiscal', 'Estatal', 'Jalisco'] };
        const { container } = render(<LawDetailSkeleton head={head} />);
        const h1 = container.querySelector('h1');
        expect(h1).toHaveTextContent('Ley de prueba');
        expect(container).toHaveTextContent('Fiscal · Estatal · Jalisco');
        // The words hold still; only what is still loading shimmers.
        expect(h1?.closest('.animate-pulse')).toBeNull();
        expect(container.querySelector('main')?.closest('.animate-pulse')).not.toBeNull();
    });
});
