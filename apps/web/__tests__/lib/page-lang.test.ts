import fs from 'fs';
import path from 'path';
import { afterEach, describe, expect, it, vi } from 'vitest';
import { pageLang } from '@/lib/page-lang';

const kept = vi.hoisted(() => ({ value: undefined as string | undefined }));
vi.mock('next/headers', () => ({
    cookies: async () => ({
        get: (name: string) => (name === 'preferred-lang' && kept.value ? { value: kept.value } : undefined),
    }),
}));

afterEach(() => { kept.value = undefined; });

describe('the language of a page drawn on the server', () => {
    it('is Spanish for a first visit', async () => {
        expect(await pageLang(Promise.resolve({}))).toBe('es');
    });

    it('is the one the reader chose', async () => {
        kept.value = 'en';
        expect(await pageLang(Promise.resolve({}))).toBe('en');
    });

    it('is the one in the address, whatever the reader chose before', async () => {
        kept.value = 'nah';
        expect(await pageLang(Promise.resolve({ lang: 'en' }))).toBe('en');
        expect(await pageLang(Promise.resolve({ lang: 'es' }))).toBe('es');
        expect(await pageLang(Promise.resolve({ lang: ['en', 'es'] }))).toBe('en');
    });

    it('ignores a language the site does not have', async () => {
        kept.value = 'fr';
        expect(await pageLang(Promise.resolve({ lang: 'de' }))).toBe('es');
    });
});

describe('every page asks the same place for its language', () => {
    const app = path.resolve(__dirname, '../../app');
    const pages = fs.readdirSync(app, { recursive: true, encoding: 'utf8' })
        .filter((f) => f.endsWith('page.tsx'))
        .map((f) => [f, fs.readFileSync(path.join(app, f), 'utf8')] as const);

    it.each(pages)('%s', (_name, source) => {
        // Words in three languages, and a language picked by hand.
        expect(source).not.toMatch(/params\.lang\b|const lang = ['"]es['"]|get\(['"]lang['"]\)/);
        if (/^\s*nah: \{/m.test(source)) expect(source).toMatch(/useLang\(|pageLang\(/);
    });
});
