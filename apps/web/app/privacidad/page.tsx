import type { Metadata } from 'next';
import { PrivacyNotice } from '@/components/privacy/PrivacyNotice';

export const metadata: Metadata = {
  title: 'Aviso de privacidad — Tezca',
  description: 'Aviso de privacidad de Tezca: qué datos usa, para qué, con quién los comparte y cómo ejercer sus derechos.',
};

export default async function PrivacidadPage({
  searchParams,
}: {
  searchParams: Promise<{ lang?: string }>;
}) {
  const { lang } = await searchParams;
  return <PrivacyNotice requestedLang={lang === 'es' || lang === 'en' || lang === 'nah' ? lang : undefined} />;
}
