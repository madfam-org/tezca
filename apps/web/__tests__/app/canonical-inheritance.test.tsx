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
import { metadata as notFoundMetadata } from '@/app/not-found';

/**
 * Next hands a layout's metadata to every page under it. Until 2026-12-24 the
 * root layout declared the home page as canonical address, so each page that
 * declared none (the catalogue, search, the not-found page) told a crawler it
 * was a copy of the home page.
 */
describe('the canonical address is the home page\'s own, not the layout\'s', () => {
  it('the root layout declares no canonical address and no og:url', () => {
    expect(layoutMetadata.alternates).toBeUndefined();
    expect((layoutMetadata.openGraph as { url?: unknown } | undefined)?.url).toBeUndefined();
  });

  it('the home page declares its own', () => {
    expect(homeMetadata.alternates?.canonical).toBe('https://tezca.mx');
    expect((homeMetadata.openGraph as { url?: unknown }).url).toBe('https://tezca.mx');
  });

  it.each([
    ['/leyes', () => import('@/app/leyes/layout')],
    ['/busqueda', () => import('@/app/busqueda/layout')],
    ['/favoritos', () => import('@/app/favoritos/layout')],
    ['/precios', () => import('@/app/precios/layout')],
    ['/acerca-de', () => import('@/app/acerca-de/layout')],
    ['/terminos', () => import('@/app/terminos/layout')],
    ['/privacidad', () => import('@/app/privacidad/layout')],
    ['/aviso-legal', () => import('@/app/aviso-legal/layout')],
  ])('%s declares its own', async (path, load) => {
    expect((await load()).metadata.alternates?.canonical).toBe(path);
  });

  it('the not-found page has its own title, is not indexed, and has no canonical address', () => {
    expect(notFoundMetadata.title).toBe('Página no encontrada — Tezca');
    expect(notFoundMetadata.robots).toEqual({ index: false, follow: true });
    expect(notFoundMetadata.alternates).toBeUndefined();
  });
});
