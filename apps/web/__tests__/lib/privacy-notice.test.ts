import { createHash } from 'crypto';
import { describe, expect, it } from 'vitest';
import { FORM_NOTICES, PRIVACY_NOTICE, PRIVACY_NOTICE_DATE } from '@/lib/privacy-notice';

/** The Spanish words the owner approved on 2027-01-02. */
const APPROVED = '724d6acf1111d57aec4c72d3d0ca5ae4d2dc5c5b44ecf08b6e8309f653241246';

describe('the privacy notice', () => {
  it('says in Spanish exactly what the owner approved', () => {
    // A failure here means the wording changed: it goes back to the owner, with
    // a new version and a new date. Do not just replace the hash.
    const words = JSON.stringify([PRIVACY_NOTICE.es, FORM_NOTICES.es]);
    expect(createHash('sha256').update(words).digest('hex')).toBe(APPROVED);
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
