import { useSyncExternalStore } from 'react';

/**
 * `useSearchParams` over the real address of the test window, the way Next keeps
 * it in step with `history.pushState`. Mock `next/navigation` with it.
 */
const listeners = new Set<() => void>();

for (const method of ['pushState', 'replaceState'] as const) {
    const original = window.history[method].bind(window.history);
    window.history[method] = (...args) => {
        original(...args);
        listeners.forEach((listener) => listener());
    };
}
window.addEventListener('popstate', () => listeners.forEach((listener) => listener()));

export function useAddressParams() {
    const search = useSyncExternalStore(
        (listener) => {
            listeners.add(listener);
            return () => listeners.delete(listener);
        },
        () => window.location.search,
    );
    return new URLSearchParams(search);
}
