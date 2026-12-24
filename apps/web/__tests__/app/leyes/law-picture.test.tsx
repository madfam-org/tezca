// @vitest-environment node
import { afterEach, describe, expect, it, vi } from 'vitest';

/**
 * A law's preview picture is really drawn here, by the renderer the site ships.
 *
 * Every law's picture answered 502 in production from the day the route was
 * written (2026-03-17) until 2026-12-24. Its last line was
 * `tezca.mx/leyes/{id}`: two children in a `<div>` with no `display`, which the
 * renderer refuses («Expected <div> to have explicit "display: flex"…»). It
 * refuses while it streams, after the status was sent, so the connection broke
 * and the proxy answered 502. No test drew the picture, so nothing saw it.
 */

const lookup = vi.hoisted(() => ({ lookupLawHead: vi.fn() }));
vi.mock('@/lib/law-heads', () => lookup);

import Image from '@/app/leyes/[id]/opengraph-image';

const PNG = [0x89, 0x50, 0x4e, 0x47, 0x0d, 0x0a, 0x1a, 0x0a];

async function draw(id: string) {
    const response = await Image({ params: Promise.resolve({ id }) });
    // The renderer fails while the body streams: only reading it all tells.
    const bytes = new Uint8Array(await response.arrayBuffer());
    return { response, bytes };
}

const law = (over: Record<string, unknown> = {}) => ({
    kind: 'found',
    law: { id: 'cpeum', name: 'Constitución Política de los Estados Unidos Mexicanos', tier: 'federal', category: 'Constitucional', ...over },
});

describe('a law\'s preview picture', () => {
    afterEach(() => lookup.lookupLawHead.mockReset());

    it.each([
        ['a federal law with a category', 'cpeum', law()],
        ['a state law with no category', '30_75167', law({ id: '30_75167', name: 'Ley de Hacienda', tier: 'state', category: null })],
        ['a law with a very long name and id', 'x'.repeat(90), law({ name: 'Ley '.repeat(60) })],
        ['a law that could not be read', 'cpeum', { kind: 'unknown' }],
    ])('is a PNG for %s', async (_label, id, result) => {
        lookup.lookupLawHead.mockResolvedValue(result);
        const { response, bytes } = await draw(id);
        expect(response.status).toBe(200);
        expect(response.headers.get('content-type')).toBe('image/png');
        expect(Array.from(bytes.slice(0, 8))).toEqual(PNG);
        expect(bytes.length).toBeGreaterThan(2000);
    }, 30_000);

    it('answers 404 for a law that does not exist', async () => {
        lookup.lookupLawHead.mockResolvedValue({ kind: 'missing' });
        const { response } = await draw('no_existe');
        expect(response.status).toBe(404);
    });
});
