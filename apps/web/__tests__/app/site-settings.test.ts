import { describe, expect, it } from 'vitest';
import nextConfig from '@/next.config';

describe('site settings', () => {
  it('sends the usual security headers on every page, and does not name the framework', async () => {
    const [{ source, headers }] = await nextConfig.headers!();
    const sent = Object.fromEntries(headers.map(({ key, value }) => [key, value]));
    expect(source).toBe('/:path*');
    expect(sent['Strict-Transport-Security']).toBe('max-age=31536000');
    expect(sent['X-Content-Type-Options']).toBe('nosniff');
    expect(sent['Referrer-Policy']).toBe('strict-origin-when-cross-origin');
    expect(nextConfig.poweredByHeader).toBe(false);
  });

  it('sends www to the one address of the site, before any other redirect', async () => {
    const redirects = await nextConfig.redirects!();
    const [first] = Array.isArray(redirects) ? redirects : [];
    expect(first).toMatchObject({
      has: [{ type: 'host', value: 'www.tezca.mx' }],
      destination: 'https://tezca.mx/:path*',
      permanent: true,
    });
  });
});
