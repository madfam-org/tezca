import { describe, expect, it } from 'vitest';
import { render, screen } from '@testing-library/react';
import { renderToStaticMarkup } from 'react-dom/server';
import { ServedLawText } from '@/components/laws/ServedLawText';
import { articleLabel, ARTICLE_WORDS } from '@/components/laws/article-label';
import { LanguageProvider } from '@/components/providers/LanguageContext';

const served = {
    articles: [
        { article_id: '1', text: 'En los Estados Unidos Mexicanos todas las personas gozarán de los derechos humanos.' },
        { article_id: 'Artículo 2 Bis', text: 'La Nación Mexicana es única e indivisible.\nSegundo párrafo.' },
    ],
    total: 2,
    complete: true,
};

describe('ServedLawText', () => {
    it('puts every article\'s heading and text in the markup the server sends', () => {
        const html = renderToStaticMarkup(
            <LanguageProvider>
                <ServedLawText served={served} />
            </LanguageProvider>,
        );

        expect(html).toContain('Artículo 1');
        expect(html).toContain('todas las personas gozarán de los derechos humanos');
        expect(html).toContain('La Nación Mexicana es única e indivisible.');
        expect(html).toContain('Segundo párrafo.');
    });

    it('gives each article the id the reader\'s links point at', () => {
        const { container } = render(
            <LanguageProvider>
                <ServedLawText served={served} />
            </LanguageProvider>,
        );

        expect(container.querySelector('#article-1')).not.toBeNull();
        expect(screen.getByRole('article', { name: 'Artículo 1' })).toBeInTheDocument();
        expect(screen.getByRole('article', { name: 'Artículo 2 Bis' })).toBeInTheDocument();
    });

    it('keeps the line breaks of the text', () => {
        const { container } = render(
            <LanguageProvider>
                <ServedLawText served={served} />
            </LanguageProvider>,
        );
        const paragraph = container.querySelector('#article-Artículo\\ 2\\ Bis p');
        expect(paragraph?.className).toContain('whitespace-pre-wrap');
        expect(paragraph?.textContent).toContain('\n');
    });

    it('renders nothing of its own for a law with no article', () => {
        const { container } = render(
            <LanguageProvider>
                <ServedLawText served={{ articles: [], total: 0, complete: true }} />
            </LanguageProvider>,
        );
        expect(container.querySelectorAll('article')).toHaveLength(0);
    });
});

describe('articleLabel', () => {
    it.each([
        ['5', 'Artículo 5'],
        ['Artículo 5', 'Artículo 5'],
        ['articulo 5 bis', 'articulo 5 bis'],
        ['texto_completo', 'Texto Completo'],
        ['full_text', 'Texto Completo'],
        ['Primero Transitorio', 'Artículo Primero Transitorio'],
    ])('names %s «%s»', (id, label) => {
        expect(articleLabel(id, ARTICLE_WORDS.es)).toBe(label);
    });

    it('uses the words of the language', () => {
        expect(articleLabel('5', ARTICLE_WORDS.en)).toBe('Article 5');
        expect(articleLabel('texto_completo', ARTICLE_WORDS.nah)).toBe('Mochi Tlahcuilōlli');
    });
});
