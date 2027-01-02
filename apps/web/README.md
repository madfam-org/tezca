# Public Portal (Web)

The citizen-facing web application for searching and reading Mexican laws.

## Features
- **Law Search**: Full-text search with faceted filters (tier, category, status, law_type, state) and autocomplete typeahead.
- **Faceted Aggregations**: Live result counts from Elasticsearch (by_tier, by_category, by_status, by_law_type, by_state).
- **Law Visualization**: Clean, readable presentation with hierarchical TOC (tree/flat toggle), version timeline, cross-reference panel.
- **Comparison**: Side-by-side law comparison with word-level diff highlighting, sync scroll, metadata panel, and mobile tabs.
- **6-Format Export**: TXT/PDF/LaTeX/DOCX/EPUB/JSON with tier-based rate limits (anon/free/premium).
- **Related Laws**: Elasticsearch more_like_this recommendations on law detail pages.
- **Cmd+K Search**: Global search overlay with debounced suggestions and keyboard navigation.
- **Citation Export**: Legal citation + BibTeX copy from article viewer.
- **Browse Pages**: Browse by Category (/categorias/) and by State (/estados/) with API-backed counts.
- **Dashboard**: Real-time statistics with 6-card grid (federal, state, municipal, legislative, non-legislative, articles).
- **Legal Pages**: Terms & Conditions, Legal Disclaimer, Privacy Policy — trilingual ES/EN/NAH.
- **Site Footer**: Navigation links, official sources, disclaimer bar, copyright notice.
- **Disclaimer Banner**: Dismissable homepage notice with localStorage persistence.
- **Trilingual Support**: ES/EN/NAH (Classical Nahuatl) language toggle across all UI components (law content remains Spanish-only).
- **SEO**: JSON-LD (Legislation + WebSite + Organization), dynamic OG images, canonical URLs, alternates. A law page's head comes from an in-memory inventory of every law (`lib/law-heads.ts`, one request to `/law-heads/`), never from a request per page: the per-page request was throttled and rendered «Ley no encontrada». The law's text is in the page as served: the server reads it on the visitor's behalf and keeps it in memory (`lib/law-text.ts`), and the reader shows it at once in place of the loading placeholders. The sitemap (`app/sitemap.ts`) renders per request and lists every law from an inventory read through `INTERNAL_API_URL` (`lib/sitemap-laws.ts`, kept in memory 24 h): one request to `/law-index/`, whose update times become each law's `lastModified`. If that fails it falls back to paging `/laws/` in the background (one page at a time, waits out `429 Retry-After`). A request waits at most 15 s; until a new pod's first complete paged read finishes (over an hour, given the API's anonymous rate limit) it lists the laws read so far and logs an error with the missing count.
- **Dynamic OG Images**: Per-law opengraph images via Next.js ImageResponse. The renderer refuses a `<div>` with more than one child and no `display`; `__tests__/app/leyes/law-picture.test.tsx` draws the picture for real, so write new markup against it.
- **Homepage**: FeaturedLaws grid, QuickLinks, recently viewed, jurisdiction cards.

## Routes

| Route | Description |
|-------|-------------|
| `/` | Homepage with dashboard, search, and jurisdiction cards |
| `/busqueda` | Advanced law search with filters |
| `/leyes` | Law catalog |
| `/leyes/[id]` | Individual law detail page |
| `/comparar` | Side-by-side law comparison |
| `/categorias` | Browse laws by legal category |
| `/categorias/[category]` | Laws in a specific category |
| `/estados` | Browse laws by Mexican state |
| `/estados/[state]` | Laws in a specific state |
| `/favoritos` | Bookmarked laws |
| `/acerca-de` | About page |
| `/terminos` | Terms & Conditions (trilingual) |
| `/aviso-legal` | Legal Disclaimer (trilingual) |
| `/privacidad` | Privacy notice, in Spanish and English; in Náhuatl it shows the Spanish text |

### Route Redirects

As of Phase 9, all primary routes use Spanish paths. The old English routes (`/search`, `/laws`, `/laws/[id]`, `/compare`) return **301 permanent redirects** to their Spanish equivalents (`/busqueda`, `/leyes`, `/leyes/[id]`, `/comparar`). Existing bookmarks and external links will continue to work.

## Tech Stack
- **Framework**: Next.js 16 (App Router)
- **UI**: React 19, Tailwind CSS 4, @tezca/ui (Shadcn)
- **Search**: Elasticsearch Integration (faceted aggregations)
- **Testing**: Vitest + @testing-library/react (33 test files, 229 tests) + Playwright E2E (8 specs)

## Development

Start the development server from the root of the monorepo:

```bash
npm run dev --workspace=apps/web
```

The portal will be available at [http://localhost:3000](http://localhost:3000).

## Testing

```bash
cd apps/web && npx vitest run
```
