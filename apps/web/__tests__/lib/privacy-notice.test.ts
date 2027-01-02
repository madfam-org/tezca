import { createHash } from 'crypto';
import { describe, expect, it } from 'vitest';
import { FORM_NOTICES, PRIVACY_NOTICE, PRIVACY_NOTICE_DATE } from '@/lib/privacy-notice';

/** The words the owner approved on 2027-01-02, by language: version 1.1. */
const APPROVED = {
  es: '7885cf0a24d698844c40aa3d2166d6f73a432c57ab4e18b79b40e90c370d9d44',
  en: '2deea579ff43152b962abdaf6c9708ce675fdebea1ed5520a3e68d990cdbb45b',
};

describe('the privacy notice', () => {
  it.each(['es', 'en'] as const)('says in %s exactly what the owner approved', (lang) => {
    // A failure here means the wording changed: it goes back to the owner, with
    // a new version and a new date. Do not just replace the hash.
    const words = JSON.stringify([PRIVACY_NOTICE[lang], FORM_NOTICES[lang]]);
    expect(createHash('sha256').update(words).digest('hex')).toBe(APPROVED[lang]);
  });

  it('has the same sections, paragraphs and points in English', () => {
    const shape = (lang: 'es' | 'en') =>
      PRIVACY_NOTICE[lang].map((s) => s.blocks.map((b) => ('items' in b ? b.items.map((i) => Boolean(i.lead)) : 'text')));
    expect(shape('en')).toEqual(shape('es'));
    expect(Object.keys(FORM_NOTICES.en)).toEqual(Object.keys(FORM_NOTICES.es));
  });

  it('carries a real date', () => {
    expect(PRIVACY_NOTICE_DATE).toMatch(/^20\d\d-\d\d-\d\d$/);
    expect(Number.isNaN(Date.parse(PRIVACY_NOTICE_DATE))).toBe(false);
  });
});
