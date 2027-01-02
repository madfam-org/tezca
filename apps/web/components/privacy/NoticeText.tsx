import Link from 'next/link';
import { PRIVACY_MAILBOX, PRIVACY_NOTICE_ADDRESS } from '@/lib/privacy-notice';

const LINK = 'underline underline-offset-2 hover:text-foreground transition-colors';

/** Cuts a text at every place that names `mark`, and keeps the mark as a part. */
const cutAt = (mark: string) => (text: string) =>
  text.split(mark).flatMap((part, i) => (i === 0 ? [part] : [mark, part]));

/** A sentence of the notice, with its mailbox and its address as links. */
export function NoticeText({ text }: { text: string }) {
  const parts = cutAt(PRIVACY_MAILBOX)(text).flatMap(cutAt(PRIVACY_NOTICE_ADDRESS));
  return parts.map((part, i) => {
    if (part === PRIVACY_MAILBOX) {
      return <a key={i} href={`mailto:${part}`} className={LINK}>{part}</a>;
    }
    if (part === PRIVACY_NOTICE_ADDRESS) {
      return <Link key={i} href="/privacidad" className={LINK}>{part}</Link>;
    }
    return part;
  });
}
