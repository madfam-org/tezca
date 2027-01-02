import { createHash } from 'crypto';
import { describe, expect, it } from 'vitest';
import { FORM_NOTICES, PRIVACY_NOTICE, PRIVACY_NOTICE_DATE } from '@/lib/privacy-notice';

/** The words the owner approved on 2027-01-02, by language. */
const APPROVED = {
  es: 'a196b461438a6643692dc52eaef20ac0fcc743a8b052347baa6befddda892f41',
  en: '2230bd4a9dc3af24cc62be121aee9ba21e28a3195b9e31eb07d5b376836d2ac8',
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
