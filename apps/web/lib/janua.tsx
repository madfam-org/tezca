'use client';

import { type ReactNode, useState } from 'react';
import { JanuaProvider as BaseJanuaProvider } from '@janua/nextjs';
import { serverSafeJanuaConfig } from './janua-config';

const CONFIG = {
  baseURL: process.env.NEXT_PUBLIC_JANUA_ISSUER_URL || process.env.NEXT_PUBLIC_JANUA_BASE_URL || 'https://auth.madfam.io',
  apiKey: process.env.NEXT_PUBLIC_JANUA_PUBLISHABLE_KEY || '',
};

/**
 * What Janua's sign-up form needs around it, and nothing else does: who is
 * signed in comes from `lib/session.ts`. Put it around that form only. It asks
 * Janua for a session as soon as it is on a page, which an anonymous reader
 * does not have (three refused calls on every page until 2027-01).
 *
 * On the server the client is built with `autoRefreshTokens: false`: the SDK
 * left one interval per server render (see `lib/janua-config.ts`).
 */
export function JanuaProvider({ children }: { children: ReactNode }) {
  const [config] = useState(() => serverSafeJanuaConfig(CONFIG));
  return <BaseJanuaProvider config={config}>{children}</BaseJanuaProvider>;
}
