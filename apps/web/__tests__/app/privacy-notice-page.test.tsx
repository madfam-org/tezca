import { fireEvent, render, screen } from '@testing-library/react';
import { beforeEach, describe, expect, it, vi } from 'vitest';
import { FormNotice } from '@/components/privacy/FormNotice';
import { PrivacyNotice } from '@/components/privacy/PrivacyNotice';
import { LanguageProvider } from '@/components/providers/LanguageContext';

vi.mock('@/lib/analytics/posthog', () => ({ trackEvent: vi.fn() }));

const page = (requestedLang?: 'es' | 'en' | 'nah') =>
  render(
    <LanguageProvider>
      <PrivacyNotice requestedLang={requestedLang} />
    </LanguageProvider>,
  );

beforeEach(() => localStorage.clear());

describe('/privacidad', () => {
  it('no longer says that Tezca collects nothing', () => {
    page();
    expect(screen.getByRole('heading', { level: 1 })).toHaveTextContent('Aviso de privacidad');
    expect(document.body.textContent).not.toMatch(/no recopila/i);
    expect(screen.getByText('Si descarga una ley:')).toBeInTheDocument();
    expect(screen.getByText(/Versión tezca-aviso\/1\.0\. Vigente desde el \d+ de \w+ de 20\d\d\./)).toBeInTheDocument();
    expect(screen.getAllByRole('heading', { level: 2 })).toHaveLength(8);
  });

  it('links the mailbox wherever it is named', () => {
    page();
    const links = screen.getAllByRole('link', { name: 'privacy@madfam.io' });
    expect(links.length).toBeGreaterThan(3);
    for (const link of links) expect(link).toHaveAttribute('href', 'mailto:privacy@madfam.io');
  });

  it('opens in English from its address, and the reader can go back to Spanish', () => {
    page('en');
    expect(screen.getByRole('heading', { level: 1 })).toHaveTextContent('Privacy notice');
    expect(screen.getByText(/the Spanish text prevails/)).toBeInTheDocument();
    fireEvent.click(screen.getByRole('button', { name: 'Cambiar a español' }));
    expect(screen.getByRole('heading', { level: 1 })).toHaveTextContent('Aviso de privacidad');
  });

  it('reads the Spanish notice in Náhuatl, marked as Spanish', () => {
    page('nah');
    expect(screen.getByRole('article')).toHaveAttribute('lang', 'es');
    expect(screen.getByRole('heading', { level: 1 })).toHaveTextContent('Aviso de privacidad');
  });
});

describe('the text under a form', () => {
  it('names who uses the data and links to the full notice', () => {
    render(
      <LanguageProvider>
        <FormNotice kind="newsletter" />
      </LanguageProvider>,
    );
    expect(screen.getByText(/Innovaciones MADFAM, S\.A\.S\. de C\.V\. \(Cuernavaca, Morelos, México\)/)).toBeInTheDocument();
    expect(screen.getByRole('link', { name: 'tezca.mx/privacidad' })).toHaveAttribute('href', '/privacidad');
  });
});
