import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest';
import { buildBibtexCitation, buildCitationText, type CitedLaw } from '@/lib/legal-citation';
import { useMexicoTime } from '../helpers/mexico-time';

const PDF = 'https://www.diputados.gob.mx/LeyesBiblio/pdf/LISR.pdf';
const federal: CitedLaw = {
    tier: 'federal',
    law_type: 'legislative',
    status: 'vigente',
    version: {
        publication_date: '2024-04-01',
        dof_url: PDF,
        change_summary: 'Texto consolidado. Última reforma DOF 01-04-2024.',
    },
};

/** Ruling TZS-6 and finding F14. */
describe('what a reader copies to cite a law', () => {
    useMexicoTime();
    beforeEach(() => {
        vi.useFakeTimers();
        vi.setSystemTime(new Date('2027-01-02T18:00:00Z'));
    });
    afterEach(() => {
        vi.useRealTimers();
    });

    it('says the text is not official, its date, its state and the day it was read', () => {
        expect(buildCitationText('Artículo 1', 'lisr', 'Ley del Impuesto sobre la Renta', federal)).toBe(
            'Art. 1, Ley del Impuesto sobre la Renta, última reforma 1 de abril de 2024, vigente. '
                + 'Texto no oficial, tezca.mx/leyes/lisr, consultado el 2 de enero de 2027.',
        );
    });

    it('never writes DOF beside a law of a state, and leaves out what is not known', () => {
        const state = { tier: 'state', status: 'unknown', version: { publication_date: null } };
        expect(buildCitationText('4', 'jalisco_1', 'Ley de Agua', state)).toBe(
            'Art. 4, Ley de Agua. Texto no oficial, tezca.mx/leyes/jalisco_1, consultado el 2 de enero de 2027.',
        );
        const dated = { ...state, status: 'abrogada', version: { publication_date: '1960-01-24' } };
        expect(buildCitationText('4', 'jalisco_1', 'Ley de Agua', dated)).toContain(
            'Ley de Agua, publicación 24 de enero de 1960, abrogada. Texto no oficial',
        );
    });

    it('BibTeX carries the source and the state of a federal law', () => {
        expect(buildBibtexCitation('1', 'lisr', 'Ley del Impuesto sobre la Renta', federal)).toBe(`@misc{lisr_art1,
  title = {Art. 1, Ley del Impuesto sobre la Renta},
  author = {{Congreso de la Unión}},
  year = {2024},
  howpublished = {Federal},
  note = {Texto no oficial. Fuente: ${PDF}. Estado: vigente. Disponible en https://tezca.mx/leyes/lisr, consultado el 2 de enero de 2027.},
}`);
    });

    it.each([
        ['a state law', { tier: 'state', law_type: 'legislative' }, 'Estatal'],
        ['a municipal law', { tier: 'municipal', law_type: 'legislative' }, 'Municipal'],
        ['a federal regulation', { tier: 'federal', law_type: 'non_legislative' }, 'Federal'],
    ])('BibTeX does not name the federal Congress as the author of %s', (_kind, law, level) => {
        const bibtex = buildBibtexCitation('1', 'x', 'X', law);
        expect(bibtex).not.toContain('Congreso');
        expect(bibtex).toContain(`howpublished = {${level}}`);
    });

    it('BibTeX gives no year when the date is not known: this year would be false', () => {
        const bibtex = buildBibtexCitation('1', 'x', 'X', { tier: 'state', version: { publication_date: null } });
        expect(bibtex).not.toContain('year');
        expect(bibtex).toContain('Fuente: no registrada. Estado: sin dato.');
    });
});
