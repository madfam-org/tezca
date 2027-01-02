import '@testing-library/jest-dom';

// jsdom has no layout, so it has no ResizeObserver; every browser we serve does.
globalThis.ResizeObserver ??= class {
    observe() {}
    unobserve() {}
    disconnect() {}
};
