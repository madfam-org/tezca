import { describe, it, expect, vi } from 'vitest';
import { renderToString } from 'react-dom/server';

// What Next does to a page it builds ahead of time: reading the query string
// leaves everything up to the nearest <Suspense> for the browser to draw.
vi.mock('next/navigation', () => ({
    usePathname: () => '/',
    useSearchParams: () => {
        throw new Error('BAILOUT_TO_CLIENT_SIDE_RENDERING');
    },
}));
vi.mock('posthog-js', () => ({ default: { __loaded: false, capture: vi.fn() } }));
vi.mock('@/lib/analytics/posthog', () => ({ initPostHog: vi.fn() }));

import { PostHogProvider } from '@/components/PostHogProvider';

describe('PostHogProvider', () => {
    it('never keeps the page out of the served HTML', () => {
        const html = renderToString(
            <PostHogProvider>
                <h1>El Espejo de la Ley</h1>
            </PostHogProvider>,
        );
        expect(html).toContain('<h1>El Espejo de la Ley</h1>');
    });
});
