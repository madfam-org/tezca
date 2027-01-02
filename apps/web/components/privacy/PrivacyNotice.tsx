'use client';

import { useEffect } from 'react';
import Link from 'next/link';
import { ArrowLeft, Globe } from 'lucide-react';
import { LanguageToggle } from '@/components/LanguageToggle';
import { useLang, type Lang } from '@/components/providers/LanguageContext';
import { PRIVACY_NOTICE, PRIVACY_NOTICE_DATE, PRIVACY_NOTICE_VERSION } from '@/lib/privacy-notice';
import { NoticeText } from './NoticeText';

const day = (locale: string) =>
  new Intl.DateTimeFormat(locale, { dateStyle: 'long', timeZone: 'UTC' }).format(new Date(PRIVACY_NOTICE_DATE));

const frame = {
  es: {
    title: 'Aviso de privacidad',
    version: `Versión ${PRIVACY_NOTICE_VERSION}. Vigente desde el ${day('es-MX')}.`,
  },
  en: {
    title: 'Privacy notice',
    version: `Version ${PRIVACY_NOTICE_VERSION}. In force since ${day('en-US')}.`,
    translation: 'This page is a translation. If it differs from the text in Spanish, the Spanish text prevails.',
  },
};

const links: Record<Lang, { back: string; terms: string }> = {
  es: { back: 'Volver al inicio', terms: 'Consultar Términos y Condiciones' },
  en: { back: 'Back to home', terms: 'View Terms and Conditions' },
  nah: { back: 'Xicmocuepa caltenco', terms: 'Xiquitta Tlanahuatilli ihuan Tlahtōltzin' },
};

/** The notice in the language of the site. Náhuatl reads the Spanish text until it has its own. */
export function PrivacyNotice({ requestedLang }: { requestedLang?: Lang }) {
  const { lang, setLang } = useLang();
  const shown = lang === 'en' ? 'en' : 'es';
  const t = frame[shown];

  // An address with ?lang= opens the page, and the site, in that language.
  useEffect(() => {
    if (requestedLang) setLang(requestedLang);
    // eslint-disable-next-line react-hooks/exhaustive-deps -- once: the reader can change it afterwards
  }, [requestedLang]);

  return (
    <div className="min-h-screen bg-background">
      <div className="container mx-auto px-4 sm:px-6 py-8 sm:py-12 max-w-3xl">
        <div className="flex items-center justify-between mb-8">
          <Link
            href="/"
            className="inline-flex items-center gap-1.5 text-sm text-muted-foreground hover:text-foreground transition-colors"
          >
            <ArrowLeft className="h-4 w-4" aria-hidden="true" />
            {links[lang].back}
          </Link>
          <LanguageToggle />
        </div>

        <article lang={shown} className="max-w-[60ch]">
          <header className="mb-10">
            <div className="flex items-center gap-3 mb-3">
              <Globe className="h-7 w-7 shrink-0 text-primary-600" aria-hidden="true" />
              <h1 className="text-2xl sm:text-3xl font-bold tracking-tight">{t.title}</h1>
            </div>
            <p className="text-sm text-muted-foreground">{t.version}</p>
            {'translation' in t && <p className="mt-1 text-sm text-muted-foreground">{t.translation}</p>}
          </header>

          <div className="space-y-10 leading-relaxed text-foreground/90">
            {PRIVACY_NOTICE[shown].map((section, i) => (
              <section key={section.title} className="space-y-4">
                <h2 className="text-lg font-semibold text-foreground text-balance">
                  {i + 1}. {section.title}
                </h2>
                {section.blocks.map((block, j) =>
                  'items' in block ? (
                    <ul key={j} className="list-disc space-y-2.5 pl-5 marker:text-muted-foreground">
                      {block.items.map((item) => (
                        <li key={item.text}>
                          {item.lead && <strong className="font-semibold text-foreground">{item.lead} </strong>}
                          <NoticeText text={item.text} />
                        </li>
                      ))}
                    </ul>
                  ) : (
                    <p key={j}>
                      <NoticeText text={block.text} />
                    </p>
                  ),
                )}
              </section>
            ))}
          </div>
        </article>

        <div className="mt-10 pt-6 border-t border-border">
          <Link
            href="/terminos"
            className="text-sm text-primary-600 hover:text-primary-700 dark:text-primary-400 dark:hover:text-primary-300 font-medium"
          >
            {links[lang].terms} &rarr;
          </Link>
        </div>
      </div>
    </div>
  );
}
