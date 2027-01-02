import { readFileSync, readdirSync } from 'node:fs';
import { join, resolve } from 'node:path';
import { describe, expect, it } from 'vitest';

/**
 * Tailwind writes no rule for a colour name that the style sheet does not define,
 * and says nothing. That is how most buttons of the site lost their fill.
 */
const WEB = resolve(__dirname, '../..');
const SHARED = resolve(WEB, '../../packages/ui/src');
const css = readFileSync(join(WEB, 'app/globals.css'), 'utf8');

const NAMES = 'primary|secondary|accent|destructive|muted|card|popover|background|foreground|border|input|ring';
const COLOUR = new RegExp(
    `(?<![\\w-])(?:bg|text|border|ring|from|via|to|fill|stroke|divide|outline)-((?:${NAMES})(?:-foreground|-\\d+)?)(?![\\w-])`,
    'g',
);

function screensIn(folder: string): string[] {
    return readdirSync(folder, { recursive: true, encoding: 'utf8' })
        .filter((name) => name.endsWith('.tsx') && !name.includes('node_modules'))
        .map((name) => join(folder, name));
}

describe('colour names', () => {
    it('are all defined in the style sheet', () => {
        const files = [join(WEB, 'app'), join(WEB, 'components'), SHARED].flatMap(screensIn);
        const used = new Set(files.flatMap((file) =>
            [...readFileSync(file, 'utf8').matchAll(COLOUR)].map((match) => match[1])));

        expect(used).toContain('primary');
        expect([...used].filter((name) => !css.includes(`--color-${name}:`))).toEqual([]);
    });

    it('have a value in light and in dark', () => {
        const block = (start: string) => css.slice(css.indexOf(start), css.indexOf('}', css.indexOf(start)));
        for (const [, name] of css.matchAll(/--color-[\w-]+: oklch\(var\(--([\w-]+)\)\)/g)) {
            expect(block(':root {'), name).toContain(`--${name}:`);
            expect(block('.dark {'), name).toContain(`--${name}:`);
        }
    });

    it('are also looked for in the shared components', () => {
        const source = css.match(/@source "([^"]+)"/)?.[1] ?? '';
        expect(resolve(WEB, 'app', source)).toBe(SHARED);
    });
});
