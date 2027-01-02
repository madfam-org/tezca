import '@testing-library/jest-dom';
import { vi } from 'vitest';

// A request as of a first visit: no cookie and no header. A test that needs one says so itself.
vi.mock('next/headers', () => ({
    cookies: async () => ({ get: () => undefined }),
    headers: async () => new Headers(),
}));

// jsdom has no layout, so it has no ResizeObserver; every browser we serve does.
globalThis.ResizeObserver ??= class {
    observe() {}
    unobserve() {}
    disconnect() {}
};
