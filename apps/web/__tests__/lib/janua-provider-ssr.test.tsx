// @vitest-environment node
import { createRequire } from 'node:module';
import { afterEach, describe, expect, it, vi } from 'vitest';
import { renderToString } from 'react-dom/server';
import { JanuaProvider } from '@/lib/janua';

// vitest.config.mts aliases `@janua/nextjs` to a pass-through stub. This test
// needs the REAL provider (it is the one that builds a JanuaClient per render),
// so load the installed package's ESM build by file path (its CJS build pulls
// the SDK's CJS file, which Node refuses to load as CommonJS).
vi.mock('@janua/nextjs', async () => {
  const cjsEntry = createRequire(import.meta.url).resolve('@janua/nextjs');
  return import(/* @vite-ignore */ cjsEntry.replace(/index\.js$/, 'index.mjs'));
});

const SDK_REFRESH_INTERVAL_MS = 60 * 1000;

// Server-render the provider around the sign-up form and assert it leaves no
// SDK refresh interval behind. Before the fix each render
// started a 60 s setInterval that pinned the request until the pod OOM'd.
describe('JanuaProvider server render', () => {
  afterEach(() => {
    vi.restoreAllMocks();
  });

  it('renders its children with the real @janua/nextjs provider', () => {
    const html = renderToString(
      <JanuaProvider>
        <p>child</p>
      </JanuaProvider>,
    );
    expect(html).toContain('child');
  });

  it('starts no refresh interval across 20 server renders', () => {
    const spy = vi.spyOn(globalThis, 'setInterval');
    for (let i = 0; i < 20; i++) {
      renderToString(
        <JanuaProvider>
          <p>page {i}</p>
        </JanuaProvider>,
      );
    }
    expect(spy.mock.calls.filter(([, ms]) => ms === SDK_REFRESH_INTERVAL_MS)).toHaveLength(0);
  });
});

// It asks Janua for a session wherever it is, which an anonymous reader does
// not have. So only the sign-up form has it, and always through this wrapper.
describe('where the provider is', () => {
  it('is around the sign-up form and not around every page', async () => {
    const { readFileSync } = await import('node:fs');
    const { resolve } = await import('node:path');
    const read = (file: string) => readFileSync(resolve(__dirname, '../..', file), 'utf8');
    expect(read('app/layout.tsx')).not.toMatch(/JanuaProvider|@janua\/nextjs/);
    const login = read('app/login/page.tsx');
    expect(login).toMatch(/import\s*\{\s*JanuaProvider\s*\}\s*from\s*["']@\/lib\/janua["']/);
    expect(login).toMatch(/<JanuaProvider>\s*<SignUp/);
  });
});
