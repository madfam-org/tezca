// Guards the standing rule on the MADFAM ecosystem banner (2026-12-06): it never
// renders inside the app (account, admin, welcome, sign-in, and the screens where
// the product is in use); only on the landing paths of
// lib/ecosystem-banner-surfaces.ts.
//
// Since owner ruling CS-3 (2026-12-06, RFC 0079) the list is empty: the banner
// renders on no route at all until a single-offer placement is ruled.
//
// The guard fails when:
//   - a route starts rendering the banner without this file's pinned list
//     being changed too (two edits, so it cannot happen by accident);
//   - a path that looks like an app surface is put on the list at all;
//   - the banner package is imported anywhere but the one gated mount, or the
//     mount stops asking the gate.
import { readFileSync, readdirSync } from 'node:fs';
import path from 'node:path';
import { describe, expect, it } from 'vitest';

import { isEcosystemBannerSurface } from '@/lib/ecosystem-banner-surfaces';

const ROOT = path.resolve(__dirname, '..', '..');
const APP = path.join(ROOT, 'app');
const SOURCE_DIRS = ['app', 'components', 'hooks', 'lib', 'contexts'];

function walk(dir: string): string[] {
    return readdirSync(dir, { withFileTypes: true }).flatMap((entry) => {
        const full = path.join(dir, entry.name);
        return entry.isDirectory() ? walk(full) : [full];
    });
}

function sourceFiles(): string[] {
    return SOURCE_DIRS.flatMap((dir) => {
        try {
            return walk(path.join(ROOT, dir));
        } catch {
            return [];
        }
    }).filter((file) => /\.(tsx|ts)$/.test(file));
}

/**
 * Every page route of the app, as a URL path. Route groups `(name)` are not part
 * of the URL, and a folder that starts with `_` is not a route at all.
 */
function pageRoutes(): string[] {
    return walk(APP)
        .filter((file) => /[\\/]page\.(tsx|ts|jsx|js)$/.test(file))
        .filter((file) => !/(^|[\\/])_/.test(path.relative(APP, file)))
        .map((file) => {
            const segments = path
                .relative(APP, path.dirname(file))
                .split(path.sep)
                .filter((segment) => segment && !/^\(.*\)$/.test(segment));
            return `/${segments.join('/')}`;
        })
        .sort();
}

// The only routes that may render the banner: none since CS-3. Changing this
// list is a product decision (an owner-ruled single-offer placement), not a
// refactor.
const PINNED_BANNER_ROUTES: readonly string[] = [];

// Segments that mark an app surface. None may ever render the banner.
const APP_SURFACE =
    /(^|\/)(auth|callback|login|log-in|signin|sign-in|signup|sign-up|register|onboarding|bienvenida|cuenta|admin|billing|checkout|portal|busqueda|leyes|estados|categorias|comparar|grafo|jurisprudencia|favoritos|contacto|enviar-datos)(\/|$)/i;

describe('ecosystem banner surfaces', () => {
    it('reads the route tree (a guard that read nothing must not pass)', () => {
        const routes = pageRoutes();
        expect(routes.length).toBeGreaterThanOrEqual(25);
        for (const expected of ['/', '/login', '/cuenta', '/admin', '/precios', '/busqueda']) {
            expect(routes).toContain(expected);
        }
    });

    it('renders on the pinned landing routes and on no other route', () => {
        expect(pageRoutes().filter((route) => isEcosystemBannerSurface(route))).toEqual(
            PINNED_BANNER_ROUTES
        );
    });

    it('never lists an app surface, pinned or not', () => {
        for (const route of PINNED_BANNER_ROUTES) {
            expect(route).not.toMatch(APP_SURFACE);
        }
        for (const route of pageRoutes().filter((r) => APP_SURFACE.test(r))) {
            expect(isEcosystemBannerSurface(route), route).toBe(false);
        }
    });

    it('renders nothing on sign-in, account, admin or product screens', () => {
        for (const appPath of [
            '/login',
            '/login/',
            '/auth/callback',
            '/bienvenida',
            '/cuenta',
            '/cuenta/billing',
            '/cuenta/apikeys',
            '/admin',
            '/busqueda',
            '/leyes/123',
            '/estados/jalisco',
            '/favoritos',
            '/contribuir/enviar-datos',
        ]) {
            expect(isEcosystemBannerSurface(appPath), appPath).toBe(false);
        }
    });

    it('renders nothing on an unknown or missing path (default-deny)', () => {
        for (const unknown of ['/', '/acerca-de', '/cobertura', '/contribuir', '/convocatoria', '/desarrolladores', '/precios', '/a-route-added-later', '/precios/empresas', '', null, undefined]) {
            expect(isEcosystemBannerSurface(unknown), String(unknown)).toBe(false);
        }
    });

    it('has one mount, and that mount asks the gate', () => {
        const importers = sourceFiles()
            .filter((file) => /from ['"]@madfam\/ecosystem-banner['"]/.test(readFileSync(file, 'utf8')))
            .map((file) => path.relative(ROOT, file).split(path.sep).join('/'))
            .sort();
        // The platform list module imports only the package's defaults and type.
        expect(importers).toEqual([
            'components/EcosystemBannerClient.tsx',
            'lib/ecosystem-banner-platforms.ts',
        ]);
        expect(readFileSync(path.join(ROOT, 'lib', 'ecosystem-banner-platforms.ts'), 'utf8')).not.toMatch(
            /\bEcosystemBanner\b/
        );

        const mount = readFileSync(path.join(ROOT, 'components', 'EcosystemBannerClient.tsx'), 'utf8');
        expect(mount).toMatch(/if \(!isEcosystemBannerSurface\(pathname\)\) return null;/);
        expect(mount).not.toMatch(/forceVisible/);

        const users = sourceFiles()
            .filter((file) => !file.endsWith(`${path.sep}EcosystemBannerClient.tsx`))
            .filter((file) => /\bEcosystemBannerClient\b/.test(readFileSync(file, 'utf8')))
            .map((file) => path.relative(ROOT, file).split(path.sep).join('/'));
        expect(users).toEqual(['app/layout.tsx']);
    });
});
