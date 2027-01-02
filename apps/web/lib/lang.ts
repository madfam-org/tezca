/** The three languages of the site, and the one cookie that tells the server which one a reader chose. */
export type Lang = 'es' | 'en' | 'nah';

/** How each language writes numbers and dates. Nahuatl uses the Mexican way. */
export const LOCALE_MAP: Record<Lang, string> = { es: 'es-MX', en: 'en-US', nah: 'es-MX' };

/** Same name as the key in `localStorage`, where the browser has always kept the choice. */
export const LANG_COOKIE = 'preferred-lang';

const ONE_YEAR = 60 * 60 * 24 * 365;

/** The value as a language of the site, or null. An address can repeat `?lang=`; the first one counts. */
export function asLang(value: string | string[] | null | undefined): Lang | null {
  const one = Array.isArray(value) ? value[0] : value;
  return one === 'es' || one === 'en' || one === 'nah' ? one : null;
}

/** In the browser: the language the cookie names, or null when none was chosen. */
export function langInCookie(): Lang | null {
  const match = document.cookie.match(new RegExp(`(?:^|;\\s*)${LANG_COOKIE}=([^;]*)`));
  return asLang(match?.[1]);
}

/** In the browser: keep the choice where the server can read it. It says nothing but the language. */
export function keepLangInCookie(lang: Lang): void {
  const secure = window.location.protocol === 'https:' ? '; secure' : '';
  document.cookie = `${LANG_COOKIE}=${lang}; path=/; max-age=${ONE_YEAR}; samesite=lax${secure}`;
}
