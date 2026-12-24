import { createHash } from 'node:crypto';
import { existsSync, readdirSync, readFileSync, statSync } from 'node:fs';
import { join } from 'node:path';
import { describe, expect, it, vi } from 'vitest';

// The layout and the home page pull in fonts and client components this test
// has no use for: only their `metadata` exports are read.
vi.mock('next/font/google', () => ({
  Inter: () => ({ variable: 'inter' }),
  Source_Serif_4: () => ({ variable: 'serif' }),
  JetBrains_Mono: () => ({ variable: 'mono' }),
}));

import { metadata as layoutMetadata } from '@/app/layout';
import { metadata as homeMetadata } from '@/app/page';
import { OG_CARD } from '@/lib/og-card';
import { config as middlewareConfig } from '@/middleware';

const WEB = join(__dirname, '..', '..');
const APP = join(WEB, 'app');

/** The approved card of the brand manifest (`ecosystem/brand/preview-cards/tezca.png`
 *  in internal-devops). The probe of public hosts holds what tezca.mx serves to it by
 *  content, so a copy that was resized or saved again is not the card. */
const APPROVED_SHA256 = '0f5cbd211d41178cd72802aede0fddbf0c9fb59b92d0ba2db578055e1d0b0c6d';

function sources(dir: string): string[] {
  return readdirSync(dir).flatMap((name) => {
    const path = join(dir, name);
    if (statSync(path).isDirectory()) return sources(path);
    return /\.tsx?$/.test(name) ? [path] : [];
  });
}

describe('the link-preview card of tezca.mx', () => {
  it('is the approved card, byte for byte, as a 1200 x 630 PNG in public/', () => {
    const png = readFileSync(join(WEB, 'public', OG_CARD.url));
    expect(png.subarray(1, 4).toString('ascii')).toBe('PNG');
    expect([png.readUInt32BE(16), png.readUInt32BE(20)]).toEqual([OG_CARD.width, OG_CARD.height]);
    expect(createHash('sha256').update(png).digest('hex')).toBe(APPROVED_SHA256);
  });

  it('is declared by the root layout, on an absolute tezca.mx address', () => {
    expect(String(layoutMetadata.metadataBase)).toBe('https://tezca.mx/');
    expect(layoutMetadata.openGraph?.images).toEqual([OG_CARD]);
  });

  it('is declared by the home page, whose own openGraph replaces the layout\'s', () => {
    expect(homeMetadata.openGraph?.images).toEqual([OG_CARD]);
    expect(homeMetadata.twitter).toMatchObject({ card: 'summary_large_image', images: [OG_CARD] });
  });

  it('carries its size, its type and words for a person who cannot see it', () => {
    expect(OG_CARD).toMatchObject({ width: 1200, height: 630, type: 'image/png' });
    expect(OG_CARD.alt.length).toBeGreaterThan(20);
  });

  it('is not intercepted by the middleware, so it is never sent to sign-in', () => {
    const matcher = new RegExp(`^${middlewareConfig.matcher[0]}$`);
    expect(matcher.test(OG_CARD.url)).toBe(false);
    expect(matcher.test('/leyes')).toBe(true);
  });

  it('has no generated picture at the root, which would take the card\'s place', () => {
    expect(existsSync(join(APP, 'opengraph-image.tsx'))).toBe(false);
  });

  // Next replaces a layout's whole `openGraph` when a page declares its own
  // (a shallow merge), so a page that declares one and names no picture has none.
  it('is named by every page that declares its own openGraph, except the pages that draw their own picture', () => {
    const declaring = sources(APP).filter((path) => /\bopenGraph:\s*\{/.test(readFileSync(path, 'utf-8')));
    expect(declaring.length).toBeGreaterThanOrEqual(8);
    const without = declaring.filter((path) => {
      if (existsSync(join(path, '..', 'opengraph-image.tsx'))) return false;
      const text = readFileSync(path, 'utf-8');
      const blocks = text.match(/\bopenGraph:\s*\{/g)?.length ?? 0;
      const named = text.match(/\bimages:\s*\[OG_CARD\]/g)?.length ?? 0;
      return named < blocks;
    });
    expect(without.map((path) => path.slice(APP.length + 1))).toEqual([]);
  });
});
