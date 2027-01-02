import fs from 'fs';
import path from 'path';
import { describe, expect, it } from 'vitest';

/** Words the site uses that are wrong in Spanish without their accent. Addresses, keys and search terms have no spaces around them or are left out. */
const UNACCENTED = /(?<![\w/.-])(pagina|busqueda|analisis|metodos|credito|debito|legislacion|jurisdiccion|categorias?|rapidamente|articulos?|juridic[oa]s?|basic[oa]s|academic[oa]s|comparacion|informacion)(?![\w/.-])/i;

describe('Spanish on the site keeps its accents', () => {
    const web = path.resolve(__dirname, '../..');
    const files = ['app', 'components', 'lib'].flatMap((dir) =>
        fs.readdirSync(path.join(web, dir), { recursive: true, encoding: 'utf8' })
            .filter((f) => /\.tsx?$/.test(f) && !/^admin/.test(f))
            .map((f) => path.join(dir, f)));

    it('in every sentence', () => {
        const wrong = files.flatMap((file) =>
            fs.readFileSync(path.join(web, file), 'utf8').split('\n').flatMap((line, i) => {
                if (/^\s*(\/\/|\/?\*)/.test(line)) return [];
                const sentences = [...line.matchAll(/'((?:[^'\\]|\\.)*)'|"([^"]*)"/g)].map((m) => m[1] ?? m[2]);
                return sentences.filter((s) => s.includes(' ') && UNACCENTED.test(s)).map((s) => `${file}:${i + 1} ${s}`);
            }));
        expect(wrong).toEqual([]);
    });
});
