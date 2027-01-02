import { render } from '@testing-library/react';
import { afterEach, describe, expect, it, vi } from 'vitest';

const baseProvider = vi.hoisted(() =>
  vi.fn(({ children }: { children: React.ReactNode; config: unknown }) => <>{children}</>),
);
vi.mock('@janua/nextjs', () => ({ JanuaProvider: baseProvider }));

import { JanuaProvider } from '@/lib/janua';

// jsdom: `window` exists, so this is the browser path.
describe('JanuaProvider in the browser', () => {
  afterEach(() => {
    baseProvider.mockClear();
  });

  it('renders its children and leaves the SDK its own refresh setting', () => {
    const { getByText } = render(<JanuaProvider><p>child</p></JanuaProvider>);
    expect(getByText('child')).toBeInTheDocument();
    expect(Object.keys(baseProvider.mock.calls[0][0].config as object).sort()).toEqual(['apiKey', 'baseURL']);
  });

  it('keeps the config identity stable across re-renders', () => {
    const { rerender } = render(<JanuaProvider><p>a</p></JanuaProvider>);
    rerender(<JanuaProvider><p>b</p></JanuaProvider>);
    const configs = baseProvider.mock.calls.map(([props]) => props.config);
    expect(configs.length).toBeGreaterThanOrEqual(2);
    for (const c of configs) expect(c).toBe(configs[0]);
  });
});
