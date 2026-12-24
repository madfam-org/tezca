import { readFileSync } from 'node:fs';
import path from 'node:path';
import { describe, expect, it } from 'vitest';
import { CATEGORY_LABELS, categoryLabel, knownTier, tierLabel } from '@/lib/law-labels';

/**
 * Every value the column `category` held in the inventory of 2026-12-24
 * (`/law-heads/`, 30,579 laws, 40 distinct values). When the ingest writes a
 * new one, add it here and give it a word in `lib/law-labels.ts`: until then
 * the reader sees it spelled out from its key, possibly in English.
 */
const LIVE_CATEGORIES = [
  'ley', 'acuerdo', 'otros', 'reglamento', 'decreto', 'constitucion', 'codigo', 'ley_organica', 'manual',
  'uncategorized', 'lineamientos', 'Reglamento', 'norma_oficial_mexicana', 'circular', 'resolución_miscelánea_fiscal',
  'fiscal', 'unknown', 'commercial', 'environmental', 'labor', 'constitutional', 'administrative', 'criminal',
  'intellectual_property', 'social', 'energy', 'financial', 'civil', 'biotechnology', 'agrarian', 'consumer',
  'telecommunications', 'education', 'electoral', 'privacy', 'health', 'security', 'transparency', 'migration', 'federal',
];
const SHOWS_NOTHING = ['uncategorized', 'unknown', 'otros', 'federal'];

/** A word a reader is shown: it opens with a capital and holds no separator of a key. */
const A_WORD = /^\p{Lu}[\p{L} ]+$/u;

describe('lib/law-labels: the category', () => {
  it('holds the forty values the inventory held', () => {
    expect(new Set(LIVE_CATEGORIES).size).toBe(40);
  });

  it.each(LIVE_CATEGORIES.filter((value) => !SHOWS_NOTHING.includes(value)))('has a Spanish word for «%s»', (value) => {
    const label = categoryLabel(value);
    expect(label).toMatch(A_WORD);
    // The ingest also writes «Reglamento», already a word; every other value is a key.
    if (value !== 'Reglamento') expect(label).not.toBe(value);
    // From the list, not spelled out from the key.
    expect(Object.values(CATEGORY_LABELS)).toContain(label);
  });

  it.each(SHOWS_NOTHING)('shows nothing for «%s», which says nothing about the law', (value) => {
    expect(categoryLabel(value)).toBeNull();
  });

  it('shows nothing for no value at all', () => {
    for (const value of [null, undefined, '', '   ']) expect(categoryLabel(value)).toBeNull();
  });

  it('reads a key whatever its case or spacing', () => {
    expect(categoryLabel('Reglamento')).toBe('Reglamento');
    expect(categoryLabel(' LEY_ORGANICA ')).toBe('Ley orgánica');
    // The accents composed and decomposed are one key.
    expect(categoryLabel('resolución_miscelánea_fiscal'.normalize('NFD'))).toBe('Resolución Miscelánea Fiscal');
  });

  it('never prints a key it does not know as a key', () => {
    expect(categoryLabel('nueva_categoria-rara')).toBe('Nueva categoria rara');
    expect(categoryLabel('___')).toBeNull();
    for (const value of ['maritime_law', 'x.y_z', 'ALGO']) {
      const label = categoryLabel(value);
      expect(label).not.toMatch(/[_.\-]/);
      expect(label?.charAt(0)).toBe(label?.charAt(0).toUpperCase());
    }
  });

  it('says of the site\'s own seven categories what /categorias says', () => {
    const page = readFileSync(path.join(__dirname, '../../app/categorias/page.tsx'), 'utf8');
    const nameOn = (slug: string) => new RegExp(`\\b${slug}: \\{\\s*es: '([^']+)'`).exec(page)?.[1];
    const pairs: Array<[string, string]> = [
      ['civil', 'civil'], ['criminal', 'penal'], ['commercial', 'mercantil'], ['fiscal', 'fiscal'],
      ['labor', 'laboral'], ['administrative', 'administrativo'], ['constitutional', 'constitucional'],
    ];
    for (const [key, slug] of pairs) {
      expect(nameOn(slug), slug).toBeTruthy();
      expect(categoryLabel(key)).toBe(nameOn(slug));
    }
  });
});

describe('lib/law-labels: the tier', () => {
  it('has a word for each tier the inventory holds', () => {
    expect([tierLabel('federal'), tierLabel('state'), tierLabel('municipal')]).toEqual(['Federal', 'Estatal', 'Municipal']);
  });

  it('reads a tier it does not know as federal, as the law page always has', () => {
    expect(tierLabel('')).toBe('Federal');
    expect(tierLabel(null)).toBe('Federal');
    expect(knownTier('State')).toBe('state');
    expect(knownTier('otra')).toBe('federal');
  });
});
