'use client';

import { useLang } from '@/components/providers/LanguageContext';
import { FORM_NOTICES, type FormNoticeKind } from '@/lib/privacy-notice';
import { NoticeText } from './NoticeText';

/**
 * The short privacy notice that the law asks for where someone types their data
 * (LFPDPPP, article 16, fraction II). There is no Náhuatl text yet, so that
 * language reads the Spanish one.
 */
export function FormNotice({ kind, className = '' }: { kind: FormNoticeKind; className?: string }) {
  const { lang } = useLang();
  const shown = lang === 'en' ? 'en' : 'es';
  return (
    <p lang={shown} className={`text-xs leading-relaxed text-muted-foreground ${className}`}>
      <NoticeText text={FORM_NOTICES[shown][kind]} />
    </p>
  );
}
