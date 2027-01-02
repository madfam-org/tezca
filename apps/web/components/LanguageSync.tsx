'use client';

import { useEffect, useRef, useSyncExternalStore } from 'react';
import { useRouter } from 'next/navigation';
import { useLang } from '@/components/providers/LanguageContext';
import { asLang, keepLangInCookie, langInCookie, type Lang } from '@/lib/lang';

const never = () => () => {};

/**
 * Keeps the whole page in one language.
 *
 * The menu and many pages are drawn in the browser, from the choice it keeps.
 * Others are drawn on the server (`lib/page-lang.ts`), which sees only the
 * address and a cookie. This tells the server of a choice and asks it for the
 * page again, and it makes an address with `?lang=` speak for the menu too.
 */
export function LanguageSync() {
  const { lang, setLang } = useLang();
  const router = useRouter();
  // Until the browser takes over, `lang` is the server's guess and not the reader's choice.
  const ready = useSyncExternalStore(never, () => true, () => false);
  const drawnIn = useRef<Lang | null>(null);

  useEffect(() => {
    if (!ready) return;

    if (drawnIn.current === null) {
      const asked = asLang(new URLSearchParams(window.location.search).get('lang'));
      drawnIn.current = asked ?? langInCookie() ?? 'es';
      if (asked && asked !== lang) {
        setLang(asked);
        return;
      }
    }

    // A reader who never chose gets no cookie.
    if (langInCookie() !== lang && (langInCookie() || lang !== 'es')) keepLangInCookie(lang);

    if (drawnIn.current === lang) return;
    drawnIn.current = lang;

    const here = new URL(window.location.href);
    if (here.searchParams.has('lang')) {
      here.searchParams.set('lang', lang);
      router.replace(`${here.pathname}${here.search}${here.hash}`, { scroll: false });
    } else {
      router.refresh();
    }
  }, [ready, lang, setLang, router]);

  return null;
}
