import { describe, expect, it } from 'vitest';
import { metadata as bienvenida } from '@/app/bienvenida/layout';
import { metadata as contacto } from '@/app/contribuir/contacto/layout';
import { metadata as enviarDatos } from '@/app/contribuir/enviar-datos/layout';
import { metadata as jurisprudencia } from '@/app/_jurisprudencia/layout';
import { metadata as leyes } from '@/app/leyes/layout';
import { metadata as login } from '@/app/login/layout';

/**
 * These pages are client components and cannot declare a title. Without their
 * layout each one carries the home page's title, in the tab and in a search
 * engine. The words are the ones the owner approved on 2027-01-02.
 */
describe('titles of the pages that are client components', () => {
    it.each([
        ['/leyes', leyes, 'Leyes — Tezca'],
        ['/jurisprudencia', jurisprudencia, 'Jurisprudencia — Tezca'],
        ['/contribuir/contacto', contacto, 'Contacto de experto — Tezca'],
        ['/contribuir/enviar-datos', enviarDatos, 'Enviar datos — Tezca'],
        ['/login', login, 'Iniciar sesión — Tezca'],
        ['/bienvenida', bienvenida, 'Bienvenido a Tezca'],
    ])('%s has its own', (_path, metadata, title) => {
        expect(metadata.title).toBe(title);
    });
});
