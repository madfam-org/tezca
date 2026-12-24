/**
 * The link-preview card (Open Graph and Twitter image) of tezca.mx.
 *
 * It is the approved card of the brand manifest, copied byte for byte: the
 * probe of public hosts holds the picture this site serves to that file by
 * content, so it is never resized or saved again in another format.
 *
 * Next replaces a layout's whole `openGraph` when a page declares its own, so
 * every page that declares one names this card too. A law page is the
 * exception: it draws its own picture (`app/leyes/[id]/opengraph-image.tsx`).
 *
 * A static file on purpose: the middleware skips paths that end in `.png`, so
 * a link-preview fetcher with no session gets the picture.
 */
export const OG_CARD = {
  url: '/og/tezca-card.png',
  width: 1200,
  height: 630,
  type: 'image/png',
  alt: 'Tezca: legislación mexicana abierta. Un espejo de obsidiana entre dos columnas.',
};
