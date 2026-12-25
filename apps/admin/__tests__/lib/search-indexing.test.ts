// @vitest-environment node
import { readFileSync } from 'node:fs';
import path from 'node:path';
import { NextRequest } from 'next/server';
import { unstable_getResponseFromNextConfig } from 'next/experimental/testing/server';
import nextConfig from '@/next.config.mjs';
import middleware from '@/middleware';

const HOST = 'https://admin.tezca.mx';

// AI crawlers are closed on app, admin and API hosts.
const AI_CRAWLERS = [
    'ClaudeBot',
    'anthropic-ai',
    'GPTBot',
    'OAI-SearchBot',
    'ChatGPT-User',
    'PerplexityBot',
    'Google-Extended',
    'CCBot',
    'Applebot-Extended',
];

describe('X-Robots-Tag', () => {
    // Next applies the config headers before the middleware runs and keeps them on
    // whatever answers, so a path matched here carries the header on any status.
    it.each([
        ['the root', '/'],
        ['a page', '/metrics'],
        ['the sign-in page', '/sign-in?from=%2F'],
        ['an API answer', '/api/health'],
        ['an API route behind sign-in', '/api/auth/me'],
        ['a static chunk', '/_next/static/chunks/main.js'],
        ['the icon', '/icon.svg'],
        ['robots.txt', '/robots.txt'],
        ['a missing file (404)', '/favicon.ico'],
        ['a missing nested page', '/no/such/page'],
    ])('is noindex, nofollow on %s', async (_label, url) => {
        const response = await unstable_getResponseFromNextConfig({ url: HOST + url, nextConfig });
        expect(response.headers.get('x-robots-tag')).toBe('noindex, nofollow');
    });

    it('covers a path that the middleware redirects to sign-in', async () => {
        const redirect = await middleware(new NextRequest(`${HOST}/`));
        expect(redirect.status).toBe(307);
        expect(redirect.headers.get('location')).toBe(`${HOST}/sign-in?from=%2F`);

        // The rule carries no condition (host, cookie, header) that could spare a response.
        const rules = (await nextConfig.headers!()).filter((rule) =>
            rule.headers.some((header) => header.key === 'X-Robots-Tag'),
        );
        expect(rules).toHaveLength(1);
        expect(rules[0].source).toBe('/:path*');
        expect(rules[0].has).toBeUndefined();
        expect(rules[0].missing).toBeUndefined();
    });
});

describe('robots.txt', () => {
    const body = readFileSync(path.resolve(__dirname, '../../app/robots.txt'), 'utf8');

    // One entry per `User-agent` line, with the rules of its group.
    const groups = new Map<string, string[]>();
    let agent = '';
    for (const line of body.split('\n')) {
        const [, key, value] = /^([A-Za-z-]+):\s*(.*)$/.exec(line) ?? [];
        if (!key) continue;
        if (key === 'User-agent') groups.set((agent = value), []);
        else groups.get(agent)!.push(`${key}: ${value}`);
    }

    it('is answered without a session, never redirected to sign-in', async () => {
        const response = await middleware(new NextRequest(`${HOST}/robots.txt`));
        expect(response.status).toBe(200);
        expect(response.headers.get('location')).toBeNull();
    });

    it('leaves search crawlers free to fetch pages and read the noindex header', () => {
        expect(groups.get('*')).toEqual(['Allow: /']);
    });

    it('closes the host to exactly the nine AI crawlers', () => {
        expect([...groups.keys()].filter((name) => name !== '*').sort()).toEqual([...AI_CRAWLERS].sort());
        for (const name of AI_CRAWLERS) expect(groups.get(name)).toEqual(['Disallow: /']);
    });

    it('says why it is shaped so', () => {
        expect(body).toMatch(/^# .*X-Robots-Tag/m);
    });
});
