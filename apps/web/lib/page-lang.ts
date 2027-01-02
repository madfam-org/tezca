import { cookies } from 'next/headers';
import { LANG_COOKIE, asLang, type Lang } from '@/lib/lang';

/**
 * The language a page drawn on the server speaks: the one its address asks for
 * (`?lang=en`, the address search engines are given), or else the one the
 * reader chose with the language button, or else Spanish.
 */
export async function pageLang(
  searchParams: Promise<{ lang?: string | string[] }>,
): Promise<Lang> {
  const asked = asLang((await searchParams).lang);
  return asked ?? asLang((await cookies()).get(LANG_COOKIE)?.value) ?? 'es';
}
