import Link from 'next/link';
import { PRIVACY_MAILBOX, PRIVACY_NOTICE_ADDRESS } from '@/lib/privacy-notice';

const LINK = 'underline underline-offset-2 hover:text-foreground transition-colors';
const PARTS = new RegExp(`(${PRIVACY_MAILBOX}|${PRIVACY_NOTICE_ADDRESS})`.replace(/\./g, '\\.'));

/** A sentence of the notice, with its mailbox and its address as links. */
export function NoticeText({ text }: { text: string }) {
  return text.split(PARTS).map((part, i) => {
    if (part === PRIVACY_MAILBOX) {
      return <a key={i} href={`mailto:${part}`} className={LINK}>{part}</a>;
    }
    if (part === PRIVACY_NOTICE_ADDRESS) {
      return <Link key={i} href="/privacidad" className={LINK}>{part}</Link>;
    }
    return part;
  });
}
