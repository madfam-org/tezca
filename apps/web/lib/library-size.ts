import { LOCALE_MAP, type Lang } from '@/lib/lang';
import { readShared } from '@/lib/shared-read';

interface LibrarySize {
  laws: number;
  articles: number;
}

/** How much Tezca holds now, or null when it could not be counted. No page writes a size by hand. */
export async function readLibrarySize(): Promise<LibrarySize | null> {
  const stats = await readShared<{ total_laws?: number; total_articles?: number }>('/stats/');
  if (!stats?.total_laws || !stats.total_articles) return null;
  return { laws: stats.total_laws, articles: stats.total_articles };
}

/** «30,574 leyes registradas y 1,258,101 artículos», or the same with no figure when there is none. */
export function librarySizePhrase(size: LibrarySize | null, lang: Lang): string {
  if (!size) {
    return { es: 'leyes y artículos', en: 'laws and articles', nah: 'tenahuatilli ihuan tlanahuatilli' }[lang];
  }
  const laws = size.laws.toLocaleString(LOCALE_MAP[lang]);
  const articles = size.articles.toLocaleString(LOCALE_MAP[lang]);
  return {
    es: `${laws} leyes registradas y ${articles} artículos`,
    en: `${laws} laws on record and ${articles} articles`,
    nah: `${laws} tenahuatilli ihuan ${articles} tlanahuatilli`,
  }[lang];
}
