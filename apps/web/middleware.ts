import { NextResponse, type NextRequest } from 'next/server';
import { createJanuaMiddleware } from '@janua/nextjs/middleware';
import { categoryExists } from '@/lib/categories';
import { INTERNAL_API_URL } from '@/lib/config';
import { lookupLawHead } from '@/lib/law-heads';
import { LAW_NOT_FOUND_PATH, lawIdOfPath, nameUnder } from '@/lib/law-route';
import { stateSlugOf } from '@/lib/states';

const janua = createJanuaMiddleware({
  jwtSecret: process.env.JANUA_SECRET_KEY || '',
  publicRoutes: ['/*'], // Everything is public — Tezca is an open-access site
});

/** Whether a path names a law, state or category that is known not to exist. */
async function namesNothing(pathname: string): Promise<boolean> {
  const lawId = lawIdOfPath(pathname);
  if (lawId !== null) return (await lookupLawHead(INTERNAL_API_URL, lawId)).kind === 'missing';

  const state = nameUnder('/estados', pathname);
  if (state !== null) return stateSlugOf(state) === null;

  const category = nameUnder('/categorias', pathname);
  return category !== null && (await categoryExists(INTERNAL_API_URL, category)) === false;
}

/**
 * A law that does not exist answers HTTP 404, decided HERE, before any page
 * renders.
 *
 * The page cannot do it. `app/loading.tsx` and `app/leyes/[id]/loading.tsx`
 * make the law page stream, and a streamed response has sent «200» before the
 * page can call `notFound()`: until 2026-12-24 a law that did not exist
 * answered 200 with a `noindex` tag (measured; the note is in
 * `__tests__/middleware.test.ts`).
 *
 * The decision is `lookupLawHead`'s, read from the same in-memory inventory the
 * page's head uses (this file holds a copy of its own; see `lib/law-heads.ts`):
 *
 *   - found:   the request goes on to the page;
 *   - missing: only a 404 from the API says so. The request is rewritten to a
 *              path nothing matches, so Next answers 404 with `app/not-found.tsx`;
 *   - unknown: nothing could be read. The request goes on to the page, which
 *              renders without the law's head. Never a 404: an API that cannot
 *              be reached must not unpublish 30,000 laws.
 *
 * A law ingested after the inventory was read is not in it; `lookupLawHead`
 * then asks the API for that one law, so it is found and not answered 404.
 *
 * States and categories follow the same rule. The 32 states are known here; a
 * category is looked up in the API's list, and passes when it cannot be read.
 */
export default async function middleware(request: NextRequest) {
  if (request.method === 'GET' || request.method === 'HEAD') {
    if (await namesNothing(request.nextUrl.pathname)) {
      return NextResponse.rewrite(new URL(LAW_NOT_FOUND_PATH, request.url), { status: 404 });
    }
  }
  return janua(request);
}

export const config = {
  matcher: [
    '/((?!_next|[^?]*\\.(?:html?|css|js(?!on)|jpe?g|webp|png|gif|svg|ttf|woff2?|ico|csv|docx?|xlsx?|zip|webmanifest)).*)',
  ],
};
