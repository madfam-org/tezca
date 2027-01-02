import { render, screen } from '@testing-library/react';
import { describe, expect, it } from 'vitest';
import { LawStatusBadge } from '@/components/laws/LawStatusBadge';
import { LanguageProvider } from '@/components/providers/LanguageContext';

const show = (status?: string | null) =>
    render(
        <LanguageProvider>
            <LawStatusBadge status={status} />
        </LanguageProvider>,
    );

describe('LawStatusBadge', () => {
    it.each([
        ['abrogada', 'Abrogada'],
        ['derogada', 'Derogada'],
    ])('marks a law with the status %s', (status, label) => {
        show(status);
        expect(screen.getByText(label)).toBeInTheDocument();
    });

    it.each(['vigente', 'unknown', null, undefined])('shows nothing for %s', (status) => {
        expect(show(status).container).toBeEmptyDOMElement();
    });
});
