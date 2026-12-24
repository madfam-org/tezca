/**
 * The Spanish word for what the API's `category` and `tier` columns hold.
 *
 * WHY THIS EXISTS. The column `category` carries raw keys, in two vocabularies
 * at once: the kind of instrument, keyed in Spanish (`ley`, `reglamento`,
 * `norma_oficial_mexicana`), and for some federal laws the subject, keyed in
 * English (`constitutional`, `labor`, `intellectual_property`). Until
 * 2026-12-24 a law's preview picture and its meta description printed the key
 * as it came, so the Constitution's picture said «constitutional» on a Spanish
 * page. This is the one list; nothing else in the app should spell these.
 *
 * The keys below are every value the inventory held on 2026-12-24 (40 of them,
 * read from `/law-heads/`). `__tests__/lib/law-labels.test.ts` pins that list,
 * so a value the ingest starts writing is noticed there.
 *
 * The seven subjects the site already names on `/categorias` (civil, penal,
 * mercantil, fiscal, laboral, administrativo, constitucional) carry the same
 * word here; the test reads that page and fails if they part.
 *
 * Spanish only. The picture and the page's head are drawn on the server, which
 * does not know the reader's language; the law page's own badges
 * (`components/laws/LawHeader.tsx`) still print the raw key in every language
 * and are not changed here.
 */

/** The kind of instrument. */
const INSTRUMENTS: Record<string, string> = {
  ley: 'Ley',
  ley_organica: 'Ley orgánica',
  constitucion: 'Constitución',
  codigo: 'Código',
  reglamento: 'Reglamento',
  decreto: 'Decreto',
  acuerdo: 'Acuerdo',
  lineamientos: 'Lineamientos',
  manual: 'Manual',
  circular: 'Circular',
  norma_oficial_mexicana: 'Norma Oficial Mexicana',
  'resolución_miscelánea_fiscal': 'Resolución Miscelánea Fiscal',
};

/** The subject of a federal law. The first seven are the site's own categories. */
const SUBJECTS: Record<string, string> = {
  civil: 'Civil',
  criminal: 'Penal',
  commercial: 'Mercantil',
  fiscal: 'Fiscal',
  labor: 'Laboral',
  administrative: 'Administrativo',
  constitutional: 'Constitucional',
  agrarian: 'Agrario',
  biotechnology: 'Biotecnología',
  consumer: 'Protección al consumidor',
  education: 'Educación',
  electoral: 'Electoral',
  energy: 'Energía',
  environmental: 'Ambiental',
  financial: 'Financiero',
  health: 'Salud',
  intellectual_property: 'Propiedad intelectual',
  migration: 'Migración',
  privacy: 'Protección de datos',
  security: 'Seguridad',
  social: 'Social',
  telecommunications: 'Telecomunicaciones',
  transparency: 'Transparencia',
};

/**
 * Values that say nothing about the law, so nothing is shown for them: the two
 * the ingest writes when it could not tell, «otros», and a tier that ended up
 * in this column.
 */
const SAYS_NOTHING = new Set(['uncategorized', 'unknown', 'otros', 'federal', 'state', 'municipal']);

export const CATEGORY_LABELS: Readonly<Record<string, string>> = { ...INSTRUMENTS, ...SUBJECTS };

/** The key as the lists hold it: trimmed, lower case, composed accents. The ingest writes «Reglamento» too. */
function keyOf(raw: string): string {
  return raw.trim().normalize('NFC').toLowerCase();
}

/**
 * The word to show for a law's category, or null when there is nothing to show.
 *
 * A value this file does not know is never printed as a key: its separators
 * become spaces and its first letter a capital, so it reads as words. It may
 * then read in the wrong language, which is why the known list is pinned.
 */
export function categoryLabel(raw: string | null | undefined): string | null {
  if (!raw) return null;
  const key = keyOf(raw);
  if (!key || SAYS_NOTHING.has(key)) return null;
  const known = CATEGORY_LABELS[key];
  if (known) return known;
  const words = key.replace(/[_\-.]+/g, ' ').replace(/\s+/g, ' ').trim();
  return words ? words.charAt(0).toUpperCase() + words.slice(1) : null;
}

const TIERS: Record<string, string> = { federal: 'Federal', state: 'Estatal', municipal: 'Municipal' };

/** The word for a law's tier. A tier this file does not know reads «Federal», as the law page has always assumed. */
export function tierLabel(raw: string | null | undefined): string {
  return TIERS[keyOf(raw ?? '')] ?? TIERS.federal;
}

/** Whether a tier is one this file knows; the picture colours its chip by it. */
export function knownTier(raw: string | null | undefined): 'federal' | 'state' | 'municipal' {
  const key = keyOf(raw ?? '');
  return key === 'state' || key === 'municipal' ? key : 'federal';
}
