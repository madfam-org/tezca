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

// The REAL renderer draws; this only keeps what it was handed, so a test can
// read the words on the picture, which a PNG's bytes cannot say.
const handed = vi.hoisted(() => ({ elements: [] as unknown[] }));
vi.mock('next/og', async (original) => {
    const real = await original<typeof import('next/og')>();
    return {
        ...real,
        ImageResponse: class extends real.ImageResponse {
            constructor(...args: ConstructorParameters<typeof real.ImageResponse>) {
                handed.elements.push(args[0]);
                super(...args);
            }
        },
    };
});

import { mkdirSync, writeFileSync } from 'node:fs';
import path from 'node:path';
import Image from '@/app/leyes/[id]/opengraph-image';

/** Every piece of text in what the renderer was handed. */
function wordsOf(node: unknown): string[] {
    if (node === null || node === undefined || typeof node === 'boolean') return [];
    if (typeof node === 'string' || typeof node === 'number') return [String(node)];
    if (Array.isArray(node)) return node.flatMap(wordsOf);
    const props = (node as { props?: { children?: unknown } }).props;
    return props ? wordsOf(props.children) : [];
}

const PNG = [0x89, 0x50, 0x4e, 0x47, 0x0d, 0x0a, 0x1a, 0x0a];

async function draw(id: string) {
    const response = await Image({ params: Promise.resolve({ id }) });
    // The renderer fails while the body streams: only reading it all tells.
    const bytes = new Uint8Array(await response.arrayBuffer());
    return { response, bytes };
}

const law = (over: Record<string, unknown> = {}) => ({
    kind: 'found',
    law: { id: 'cpeum', name: 'Constitución Política de los Estados Unidos Mexicanos', tier: 'federal', category: 'constitutional', ...over },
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

    /**
     * The chips say words. Until 2026-12-24 the second chip printed the API's
     * key as it came, so the Constitution's picture said «constitutional» on a
     * Spanish page. One law per tier, and one per kind of category value: a
     * subject keyed in English, an instrument keyed in Spanish, a key with
     * separators, a key written with a capital, and the values that say nothing.
     */
    it.each([
        ['federal', 'constitutional', ['Federal', 'Constitucional']],
        ['federal', 'intellectual_property', ['Federal', 'Propiedad intelectual']],
        ['federal', 'norma_oficial_mexicana', ['Federal', 'Norma Oficial Mexicana']],
        ['state', 'ley', ['Estatal', 'Ley']],
        ['state', 'ley_organica', ['Estatal', 'Ley orgánica']],
        ['state', 'Reglamento', ['Estatal', 'Reglamento']],
        ['state', 'resolución_miscelánea_fiscal', ['Estatal', 'Resolución Miscelánea Fiscal']],
        ['municipal', 'reglamento', ['Municipal', 'Reglamento']],
        ['federal', 'uncategorized', ['Federal']],
        ['state', 'otros', ['Estatal']],
        ['federal', 'unknown', ['Federal']],
        ['federal', 'una_categoria_nueva', ['Federal', 'Una categoria nueva']],
        ['state', null, ['Estatal']],
    ])('a %s law whose category is «%s» carries the chips %j and no raw key', async (tier, category, chips) => {
        handed.elements.length = 0;
        lookup.lookupLawHead.mockResolvedValue(law({ id: 'una_ley', name: 'Ley de prueba', tier, category }));
        const { response, bytes } = await draw('una_ley');
        expect(response.status).toBe(200);
        expect(Array.from(bytes.slice(0, 8))).toEqual(PNG);

        const words = wordsOf(handed.elements.at(-1));
        // Everything but the brand, the law's name and its address is a chip.
        const shown = words.filter((w) => !['Tezca', 'El Espejo de la Ley', 'Ley de prueba'].includes(w) && !w.startsWith('tezca.mx/'));
        expect(shown).toEqual(chips);
        for (const word of shown) {
            expect(word).not.toMatch(/_/);
            if (category && word !== category) expect(word).not.toBe(category.toLowerCase());
        }
        if (category && !chips.includes(category)) expect(words).not.toContain(category);
    }, 30_000);

    // Kept for a person to look at: `SAVE_PICTURES=<folder>` writes the pictures of three real laws.
    it.runIf(process.env.SAVE_PICTURES)('writes the pictures to look at', async () => {
        const folder = process.env.SAVE_PICTURES as string;
        mkdirSync(folder, { recursive: true });
        const real = [
            ['cpeum', law()],
            ['30_75167', law({ id: '30_75167', name: 'Ley Número 573 de los Derechos de Niñas, Niños y Adolescentes del Estado de Veracruz de Ignacio de la Llave', tier: 'state', category: 'ley' })],
            ['lfda', law({ id: 'lfda', name: 'Ley Federal del Derecho de Autor', tier: 'federal', category: 'intellectual_property' })],
        ] as const;
        for (const [id, result] of real) {
            lookup.lookupLawHead.mockResolvedValue(result);
            writeFileSync(path.join(folder, `${id}.png`), (await draw(id)).bytes);
        }
    }, 60_000);

    it('answers 404 for a law that does not exist', async () => {
        lookup.lookupLawHead.mockResolvedValue({ kind: 'missing' });
        const { response } = await draw('no_existe');
        expect(response.status).toBe(404);
    });
});
