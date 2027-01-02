# Tezca Agent Operating Guide

> [!IMPORTANT]
> MADFAM-ENCLII-FIRST-LEGACY-RAW v1: This document contains legacy raw infrastructure command examples.
> Routine production operations must use Enclii web, API, or CLI. Treat raw
> `kubectl`, `helm`, SSH, provider CLI/API, `docker exec`, and direct container
> access as platform bootstrap or documented break-glass only, and record any
> missing Enclii adapter gap.


<!-- MADFAM-AGENTS-CANONICAL v1 -->

This is the canonical instruction file for Claude, Codex, and any other LLM
agent working in this repository. `CLAUDE.md` is kept only as a compatibility
redirect and should not become the source of truth again.

## Required operating doctrine

- Read this file before making repo changes.
- Prefer existing repo conventions, scripts, and docs over introducing new
  patterns.
- Preserve user work and never revert unrelated changes.
- Treat production operations as Enclii-first: use Enclii web, API, or CLI for
  provisioning, deployment, observability, domains, secrets, provider
  operations, scaling, rollback, and remediation.
- Use direct `kubectl`, `helm`, SSH, provider CLIs/APIs, `docker exec`, or
  direct container access only for platform bootstrap or documented break-glass
  emergencies when Enclii is unavailable or lacks an implemented adapter.
- Record any missing Enclii adapter gap instead of normalizing raw production

Legal/compliance data and side-effect rules:
- Treat legal texts, legal analysis, annotations, search/index data, scraper/source catalogs, official-source URLs, API keys/scopes, admin user IDs, CRM webhook payloads, billing/checkout handoffs, Selva chat prompts, Elasticsearch indexes, MCP queries, and generated exports as sensitive legal/compliance data where applicable.
- Treat scrapers/downloaders/ingestion/RMF/DOF jobs, quality backfills, cross-reference/domain classification, index rebuilds, exports, API key admin, webhook delivery, chat/LLM calls, DB migrations/seeds/resets, local docker stacks, MCP/SDK publish, and GitOps deploys as side-effectful. Run them only after an explicit operator request and the matching local guard environment variable.
- Placeholder-only secrets belong in examples and docs: Janua, Dhanam, Selva, CRM webhook, Elasticsearch, database/Redis, npm/GitHub, Sentry, R2/S3, and Tezca API keys/tokens.
- Local guard variables: `LOCAL_SERVICES=yes` for service stacks/dev servers, `LOCAL_DB=yes` for migrations/seeds, `LOCAL_DESTRUCTIVE=yes` for cleanup/reset flows, and `LOCAL_LEGAL_DATA_OPS=yes` for legal ingestion/indexing/export/webhook/chat/package-publish operations.
  access in docs or runbooks.

## Repo entrypoints

- `README.md`
- `ECOSYSTEM.md`
- `docs/`
- `infra/`
- `.github/workflows/`

## LLM context files

- `llms.txt` is the compact context index.
- `llms-full.txt` is the durable full-context map and operating contract.
- `AGENTS.md` is canonical for agent instructions.
- `CLAUDE.md` redirects here for Claude compatibility.

## Maintenance

Regenerate or repair these files with
`internal-devops/scripts/sync-agent-docs.py` from the labspace ecosystem.

---

## Legacy CLAUDE.md guidance imported on 2026-05-13

<!-- BEGIN LEGACY_CLAUDE_IMPORT -->

# CLAUDE.md -- Tezca Developer Guide

## Project Overview

Tezca (tezca.mx) is Mexico's open law platform. 30,000+ laws and 3.5M+ Elasticsearch articles covering federal, state, and municipal legislation.

**Monorepo layout:**

| Directory | Stack | Purpose |
|-----------|-------|---------|
| `apps/web` | Next.js 16 (16.4.5 floor), React 19, Tailwind 4 | Public site (tezca.mx) |
| `apps/admin` | Next.js 16 (16.4.5 floor), React 19 | Internal admin panel |
| `apps/api` | Django 5, DRF | REST API |
| `apps/indigo` | Django settings, WSGI, Celery | Django project root |
| `apps/parsers` | Python | Law text parsing pipeline |
| `apps/scraper` | Python | Federal/state/municipal scrapers |
| `packages/lib` | TypeScript | `@tezca/lib` -- shared types and utils |
| `packages/ui` | React, shadcn | `@tezca/ui` -- shared UI components |
| `packages/api-client` | TypeScript | `@tezca/api-client` -- published SDK |
| `packages/mcp-server` | Python, FastMCP | `tezca-mcp` -- MCP server for AI agents |

**License:** AGPL-3.0

---

## Dev Setup

### Prerequisites

- Python 3.11+, Poetry
- Node 20+, npm (workspaces)
- Docker and Docker Compose
- uv (for `packages/mcp-server` only)

### Infrastructure

```bash
docker compose up -d postgres redis elasticsearch
```

This starts PostgreSQL 16, Redis 7, and Elasticsearch 8.17.

### Backend

```bash
poetry install                      # core deps
poetry install -E export            # WeasyPrint, python-docx, ebooklib, jinja2
poetry install -E ocr               # pytesseract, pdf2image
poetry install -E production        # all optional deps
python manage.py migrate
python manage.py runserver
```

### Frontend

```bash
npm install                         # all workspaces
npm run dev:web                     # localhost:3000
npm run dev:admin                   # localhost:3001
npm run dev:all                     # both concurrently
```

### Required Environment Variables

| Variable | Default | Notes |
|----------|---------|-------|
| `ES_HOST` | `http://elasticsearch:9200` | Use `http://localhost:9200` outside Docker |
| `NPM_MADFAM_TOKEN` | -- | Needed in `.npmrc` for `@janua/*` and `@tezca/*` private packages |
| `NEXT_PUBLIC_API_URL` | `http://localhost:8000/api/v1` | API base for frontend apps |
| `DB_ENGINE` | sqlite3 | Set to `django.db.backends.postgresql` for Postgres |
| `INTERNAL_API_URL` | falls back to `NEXT_PUBLIC_API_URL` | Server-side API URL for reads that stay inside Docker or the cluster (`http://api:8000/api/v1` in Compose; `http://tezca-api.tezca.svc.cluster.local:8000/api/v1` in `k8s/production`). Today only the `/sitemap.xml` law inventory uses it; law, category and OG pages read `API_BASE_URL` |
| `CELERY_BROKER_URL` | `redis://localhost:6379/0` | Redis for Celery tasks |
| `TEZCA_ADMIN_USER_IDS` | `""` | Comma-separated Janua user IDs allowed admin access |
| `DHANAM_CHECKOUT_URL` | `https://app.dhan.am/checkout` | Billing checkout URL (used by tier gates) |
| `TEZCA_DEPLOYMENT` | `self-hosted` | Deployment mode. `self-hosted` caps effective tier at academic |
| `QUALITY_QUARANTINE_GRADES` | `D,F` | Comma-separated quality grades to quarantine from indexing |
| `NEXT_PUBLIC_MONETIZATION_ENABLED` | `false` | When `true`, enables full tier checkout flows. When `false` (default), shows interest-capture forms instead of paywalls |
| `NEXT_PUBLIC_UMAMI_WEBSITE_ID` | `""` | Build argument of the web image, from the repository variable `UMAMI_WEBSITE_ID`. Empty: no page sends a visit (`apps/web/lib/visits.ts`) |
| `UMAMI_INTERNAL_URL` | `""` | Where the web server finds Umami. Empty: `/api/visits` answers 404 |
| `CRM_WEBHOOK_URL` | `""` | Phynd-CRM webhook URL (e.g. `https://crm.madfam.io/api/webhooks/tezca`). No-ops when empty |
| `CRM_WEBHOOK_SECRET` | `""` | HMAC-SHA256 secret for CRM webhook signing. No-ops when empty |
| `REQUEST_LOG_PURGE_ENABLED` | `false` | Lets the `apps.api.tasks.purge_request_logs` task delete `APIUsageLog` and `SearchQuery` rows older than 90 days. While `false` the task only counts them. The task is not in `CELERY_BEAT_SCHEDULE` |
| `LAW_ALERTS_ENABLED` | `false` | Lets `apps.api.tasks.notify_followers` (daily, 21:00) write messages to people about the laws they follow. While `false` it counts them in its log and writes none. Corrections: `manage.py notify_followers --corrected LAW_ID …` |
| `CHAT_ENABLED` | `false` | Master kill-switch for `/api/v1/chat/preguntar/`. Flip to `true` once Selva onboarding lands |
| `CHAT_BACKEND` | `mock` | `mock` (deterministic, dev/test) or `selva` (production OpenAI-compatible /v1) |
| `SELVA_API_URL` | `https://selva.town/v1` | Selva endpoint when `CHAT_BACKEND=selva` (canonical public domain) |
| `SELVA_API_TOKEN` | `""` | Janua-relayed bearer token for the `tezca-selva-relay` client |
| `SELVA_DEFAULT_MODEL` | `claude-haiku-4-5` | Default LLM model for chat completions |
| `ES_USERNAME` | `""` | Elasticsearch basic-auth user (required when `xpack.security.enabled=true`, default in compose) |
| `ES_PASSWORD` | `""` | Elasticsearch basic-auth password — override `changeme-dev-only` for any non-throwaway env |
| `DB_CONNECT_TIMEOUT` | `5` | Postgres connect timeout in seconds. Tighter than kernel default to fail-fast on dead primary during CNPG failover |
| `DB_KEEPALIVES_IDLE` | `30` | TCP keepalive idle (seconds). Detect dropped conns within ~60s vs Linux default ~2h |
| `DB_CONN_MAX_AGE` | `0` | Django `CONN_MAX_AGE`. 0 = open/close per request (PgBouncer fronts the cluster) |

---

## Key Commands

### Testing

```bash
# Backend (pytest + django, 3036 passed / 18 skipped as of 2026-10-11 with PYTHONPATH=apps:.; skips and flakes: docs/guides/TESTING_STRATEGY.md)
# NOTE: run tests/integration/test_spot_check.py in a SEPARATE invocation from
# tests/pipeline/test_index_laws.py — a pre-existing fixture-pollution flake fails
# them only when batched together; each passes alone. Not a real regression.
poetry run pytest tests/ -v
poetry run pytest tests/parsers/test_parser_v2.py    # parser tests (100 tests)

# Spot-check tests (data integrity across pipeline layers)
poetry run pytest -m spotcheck -v
python manage.py spot_check --golden-set             # management command

# Official-text parity (read-only): missing/mismatched articles and transitorio
# or fe-de-erratas text under substantive ids, against a Chamber PDF
python manage.py check_source_parity --law-id liva --source-url https://www.diputados.gob.mx/LeyesBiblio/pdf/LIVA.pdf

# Sibling faults (read-only): numbers that show a Bis/Ter/27-A sibling or a
# transitorio, and suffixed articles the index lacks. Run it after a change to
# the parser, transitorios.py or index_laws; repair: docs/runbooks/suffixed-articles-reindex.md
python manage.py check_article_siblings --all --tier federal

# Registry names against the titles printed in the official PDFs (stored, no download)
poetry run pytest tests/scraper/test_registry_pdf_titles.py --no-cov

# Web (vitest, 976 tests across 108 files as of 2026-11-09; 63% coverage with all:true)
cd apps/web && npx vitest run

# Admin (vitest, 110 tests across 17 files as of 2026-12-25)
cd apps/admin && npx vitest run

# MCP server (pytest + respx, 25 passed / 8 skipped; the 8 are live-API tests gated on TEZCA_API_URL)
cd packages/mcp-server && uv sync --all-extras && uv run pytest tests/ -v

# Data recovery
python manage.py retry_failed_non_leg --dry-run          # report retryable non-leg gaps
python manage.py retry_failed_non_leg --all --batch-size 50  # retry with enhanced timeout

# Quality backfill
python manage.py backfill_quality_scores --all --dry-run     # preview
python manage.py backfill_quality_scores --all               # backfill all
python manage.py backfill_quality_scores --law-id cpeum      # single law
python manage.py backfill_quality_scores --all --force        # rescore

# Domain classification
python manage.py classify_law_domains --all --dry-run        # preview
python manage.py classify_law_domains --all                  # classify all
python manage.py classify_law_domains --law-id cpeum         # single law

# Cross-reference backfill
python manage.py backfill_cross_references --all --dry-run   # preview
python manage.py backfill_cross_references --all --batch-size 50  # backfill

# RMF (Resolución Miscelánea Fiscal) — SAT regulatory feed for Karafiel
python -m apps.scraper.federal.rmf_scraper --year 2026                # discover only
python -m apps.scraper.federal.rmf_scraper --year 2026 --download      # discover + fetch PDFs
python manage.py ingest_rmf --catalog data/rmf/catalog.json            # upsert into Law table
python manage.py ingest_rmf --catalog data/rmf/catalog.json --dry-run  # preview
# RMF rule by rule (articles 3.13.7, T-1, T-R2-1) from pinned, hashed PDFs
python manage.py ingest_rmf_rules --dry-run --source-dir <dir>          # parse + validate only
LOCAL_LEGAL_DATA_OPS=yes python manage.py ingest_rmf_rules --only <key>  # then index_laws --law-id rmf_<year>
python3 scripts/check_sat_rmf_compilations.py                          # SAT page vs manifest (run off-cluster)

# STPS agreements on training, article by article from the DOF (pinned text, all or nothing)
python manage.py ingest_stps_acuerdos --dry-run --source-dir tests/fixtures/dof  # read + check only
LOCAL_LEGAL_DATA_OPS=yes python manage.py ingest_stps_acuerdos                   # then index_laws --law-id <id>

# Law registry vs the Chamber of Deputies' index (read-only, two pages, run off-cluster)
python3 scripts/check_registry_index.py

# Feriados legales — LFT Art. 74 + CNBV días inhábiles bancarios, fed to kalya
#   Contract & vocabulary: docs/data/FERIADOS_LEGALES.md
python -c "from apps.scraper.federal.feriados_legales import extract_feriados; import json; print(json.dumps(extract_feriados(2026), default=str))"  # emit tezca.feriados_legales/v1 artifact
python manage.py ingest_feriados --year 2026 --dry-run                 # preview corpus upsert (CNBV disposición → Law/LawVersion)
python manage.py ingest_feriados --year 2026                           # upsert (needs LOCAL_LEGAL_DATA_OPS=yes)
# A new year needs its DOF codigo pinned in FeriadosDocument + Art. 1 dates in
# _CNBV_ADICIONALES first (feriados_legales.py); an unpinned year stays honestly
# seed-unverified and out of any client-facing payment vence.

# State scrapers (manual run via Celery dispatch — useful before flipping a Beat schedule)
python manage.py shell -c "from apps.scraper.scheduling.tasks import run_state_scraper; print(run_state_scraper('hidalgo'))"
# State keys registered: baja_california, durango, quintana_roo, guerrero,
# nuevo_leon, cdmx, estado_de_mexico, michoacan, san_luis_potosi, zacatecas,
# aguascalientes, hidalgo, morelos, yucatan (14 of 32; coverage 14/32 → 16/32 with Wave 1A)

# DOF health verification
python manage.py verify_dof_health                           # 7-day report
python manage.py verify_dof_health --days 30 --json          # 30-day JSON report
python manage.py verify_dof_health --run-now                 # manual DOF check

# E2E (Playwright; 16 specs across 4 browser projects)
cd apps/web && npx playwright test
cd apps/web && DATA_INTEGRITY_E2E=1 npx playwright test data-integrity.spec.ts  # live API
cd apps/web && UI_FIDELITY_E2E=1 npx playwright test e2e/ui-data-fidelity.spec.ts e2e/search-data-completeness.spec.ts  # live API
cd apps/web && AUTH_E2E=1 npx playwright test e2e/annotation-alert-flow.spec.ts  # auth required
```

### Linting and Formatting

```bash
# Python
poetry run black --check apps/ tests/ scripts/
poetry run black apps/ tests/ scripts/
poetry run isort apps/ tests/ scripts/

# JavaScript/TypeScript
npm run lint:web
npm run lint:admin
npm run lint:all
```

### Quality audits (CI-enforced)

```bash
# Block silent bare-except blocks (`except Exception: pass` etc.)
poetry run python scripts/utils/audit_silent_excepts.py

# Block files >800 LOC (with explicit allowlist for known mega-scrapers)
poetry run python scripts/utils/audit_file_sizes.py

# Capture a TLS fingerprint for a host (for HOST_FINGERPRINTS pinning)
poetry run python scripts/utils/capture_tls_fingerprint.py <host>
```

### Build

```bash
npm run build:web
npm run build:admin
npm run build:all
```

---

## Architecture

### Authentication

`CombinedAuthentication` in `apps/api/middleware/combined_auth.py` checks in order:

1. **API key** -- `X-API-Key` header, `tzk_` prefix
2. **Janua JWT** -- `Authorization: Bearer <token>`
3. **Anonymous fallback**

Admin endpoints use `_protected()` in `apps/api/urls.py`, which sets `JanuaJWTAuthentication` + `IsAuthenticated` + `IsTezcaAdmin` directly on the view class. `IsTezcaAdmin` (in `apps/api/middleware/admin_permission.py`) checks the verified Janua JWT `is_admin` claim (exactly `true`) OR user ID in `TEZCA_ADMIN_USER_IDS` env var. Organization roles in `role`/`roles` (including a bare `admin`) do not grant admin access.

### Integration Policy (Zero Touch)

Tezca is a generic multi-tenant platform. The codebase must NEVER contain:
- Hardcoded references to specific consuming services (Karafiel, Forgesight, PravaraMES, etc.)
- Client-specific routing, middleware, or business logic
- Organization-specific webhook filters or API key handling

All integrations happen through standard, client-agnostic mechanisms:
- **API Keys** (`tzk_*`) — provisioned via `provision_api_key` command, scoped by tier/domains/scopes. `apps/api/key_subjects.py` holds what `allowed_domains` means. A route with `law_id` in its address is checked by the default permission, and lists `KeySubjects` if it has permissions of its own. A route that returns many laws or their text narrows its query with `article_filter` or `law_filter`
- **Webhooks** — any subscriber can register via `/api/v1/webhooks/`, receives HMAC-signed events. Supports `domain_filter` (by category) and `law_id_filter` (by specific law official_id). SSRF-protected: URLs validated against private/reserved IPs at creation and delivery time. Payloads include `law_type` and `domains` for consumer-side routing. To subscribe one of our own services without anybody reading the secret, see [`docs/guides/WEBHOOK_SUBSCRIPTIONS.md`](docs/guides/WEBHOOK_SUBSCRIPTIONS.md)
- **REST API** — standard endpoints, rate-limited by tier
- **Django signals** — `post_save` on `Law`/`LawVersion` triggers generic `dispatch_webhook_event()`

Consuming services configure themselves to connect to Tezca, not the other way around.

### Rate Limiting

`TieredRateThrottle` in `apps/api/tier_throttles.py`, sliding window via Redis cache:

| Tier | Aliases | Per Minute | Per Hour |
|------|---------|-----------|----------|
| anon | — | 10 | 100 |
| community | — | 1,000 | 100,000 |
| essentials | `free` | 30 | 500 |
| academic | `pro`, `premium` | 60 | 2,000 |
| institutional | `enterprise` | 200 | 50,000 |
| madfam | `internal` | 200 | 50,000 |

What the website's own pages ask is counted apart (`SITE_RATE_LIMIT`, 30 a minute and 500 an hour for each reader; a plan that allows more keeps its own): a request with no API key whose `Origin` is in `CORS_ALLOWED_ORIGINS`. The table is for everything else.

A key is counted by itself, a signed-in person by their account, and everybody else by address. Every limit by address (this one, downloads, `law-index`, the public forms) takes it from `client_address()` in `apps/api/client_address.py`: the header named in `CLIENT_ADDRESS_HEADER` (default `CF-Connecting-IP`; set it empty where no edge sets one), else the last public address of `X-Forwarded-For`. An IPv6 connection counts as its /64 network. Never read those headers anywhere else.

`GET /api/v1/law-index/` (every law id, one response) and `GET /api/v1/law-heads/` (every law's name, tier, category, state, status and source, one response) replace this throttle with their own, shared: 30 requests an hour per client IP, whatever the tier (`apps/api/law_index_views.py`).

The web server is one anonymous client for every visitor and crawler at once, so a server-side read of `/laws/<id>/` per rendered page is throttled within seconds. A page that must render for every law reads an inventory instead: `/law-index/` for the sitemap, `/law-heads/` for the law page's head (`apps/web/lib/law-heads.ts`).

A law's text is too large for an inventory. The law page reads `/laws/<id>/articles/` on the visitor's behalf: the web server passes the visitor's address in `X-Forwarded-For`, which is what this throttle counts by, and the site's `Origin`, so the read spends the visitor's allowance for the site, as the same request from their browser did, and raises nobody's limit. What it reads is kept in memory, so a law already read costs no request (`apps/web/lib/law-text.ts`). A server-side read that passes no visitor address is counted against the web server itself and is refused within seconds.

### Tier-Based Access Control

6-tier hierarchy defined in `apps/api/tier_permissions.py` (single source of truth):

| Tier | Rank | Audience | Search page_size | Key Features |
|------|------|----------|-----------------|--------------|
| anon | 0 | Unauthenticated | 25 | TXT export only |
| community | 1 | Self-hosters | 1,000 | PDF/JSON export, bulk download, API keys |
| essentials | 2 | Individual researchers | 50 | PDF/JSON export, API keys |
| academic | 3 | Academic institutions | 100 | LaTeX export, bulk download, search analytics |
| institutional | 4 | Government/enterprise | 1,000 | DOCX/EPUB export, webhooks, graph API |
| madfam | 5 | Internal MADFAM | 1,000 | All features |

- `RequireFeature.of("bulk_download")` gates `bulk_articles` (non-monotonic: community has it, essentials doesn't)
- `RequireFeature.of("webhooks")` gates `create_webhook` (institutional+ only)
- `RequireFeature.of("graph_api")` gates graph endpoints (institutional+ only). Public showcase endpoint (`/api/v1/graph/showcase/`) is unauthenticated (top 50 nodes, min_weight=5)
- `RequireTier.of("academic")` for rank-based gating (monotonic features)
- `check_feature(tier, "search_analytics")` gates analytics view
- Feature flags and limits defined in `apps/api/tiers.json`
- `normalize_tier()` handles legacy names: `free`→`essentials`, `premium`/`enterprise`/`pro`→`academic`, `internal`→`madfam`
- `get_effective_tier()` caps tier at academic in self-hosted mode (`TEZCA_DEPLOYMENT=self-hosted`)

### Monetization

- **Monetization is currently disabled** (`NEXT_PUBLIC_MONETIZATION_ENABLED` defaults to `false`). Gated features show `InterestGate` (email capture) instead of `TierGate` (checkout). Set `NEXT_PUBLIC_MONETIZATION_ENABLED=true` to enable full tier checkout flows.
- `FeatureInterest` model collects email + feature intent signals at `POST /api/v1/interest/`
- Admin stats: `GET /api/v1/admin/interests/` (protected) returns counts by feature_key
- **Pricing source-of-truth**: `internal-devops/decisions/2026-04-25-tulana-ecosystem-pricing.md`. Tezca tiers: Community 199 / Essentials 599 / Institutional 1,999 MXN/mo. Anchored on Tulana v0.1 competitor band (vLex, Doctrina AI, LegalTracker MX). **Confidence: low** — pending v0.2 WTP automation.
- **PMF measurement**: per RFC 0013, NPS + Sean Ellis + retention via `@madfam/pmf-widget` → Tulana `/v1/pmf/*` endpoints. Composite PMF Score gates the `MONETIZATION_ENABLED` flip from InterestGate → checkout.
  - **Integration status (2026-04-26):** Wired into `apps/web` via `components/pmf/PmfWidgetMount.tsx`, mounted in the root `app/layout.tsx` (renders nowhere visible until activated). Gates: feature flag `NEXT_PUBLIC_PMF_WIDGET_ENABLED` (default `false`) + `auth.isAuthenticated` + path-prefix exclusion list (`/login`, `/bienvenida`, `/admin`). `productSlug=tezca`, `apiUrl=$NEXT_PUBLIC_TULANA_API_URL` (default `https://tulana-api.madfam.io`), triggers: NPS afterSession=5 / dismissCooldown=30d, Sean Ellis afterSession=3 / dismissCooldown=45d, smile after 3 `law_viewed` actions. Activation is operator-gated: requires (1) `NPM_MADFAM_TOKEN` rotation so `@madfam/pmf-widget@^0.1.0` can publish + install, (2) deletion of `apps/web/types/madfam-pmf-widget.d.ts` once the published `.d.ts` ships, (3) flipping `NEXT_PUBLIC_PMF_WIDGET_ENABLED=true` in the deployed env. The dynamic import is fail-closed — a missing module never breaks the page.
- **Monetization architecture (full ecosystem)**: `internal-devops/ecosystem/monetization-architecture-2026-04-26.md`. Tezca enforces tiers via `SubscriptionThrottleGuard` but does not mint them — Dhanam owns subscription state and fans out `subscription.activated|upgraded|cancelled` events. Tezca tier names follow Dhanam's catalogue: free, essentials, academic, institutional, enterprise (2026-11-26). `pro` and `pro_plus` remain in the catalogue but are not for sale.

### Billing

- Checkout URL: `settings.DHANAM_CHECKOUT_URL` (env `DHANAM_CHECKOUT_URL`, default `https://app.dhan.am/checkout`)
- Webhook: `POST /api/v1/billing/webhook/` — HMAC-SHA256 signed by Dhanam. A paid plan raises the keys of the one person the event proves, and its end returns them to their own tier. What an event must carry: [`docs/guides/BILLING_EVENTS.md`](docs/guides/BILLING_EVENTS.md)
- One writer: only `apps/api/subscriptions.py` lets a subscription change `APIKey.tier`. The billing stream and the older `{event, plan, user_id}` body do not
- Rolling back: leave migrations `api.0040` to `api.0043` in place. An earlier build ignores what they add, and they hold which plans ended
- Secret: `DHANAM_WEBHOOK_SECRET` env var
- Plan mappings: `tezca_community`, `tezca_essentials`, `tezca_academic`, `tezca_institutional`, `tezca_madfam` → corresponding tiers (legacy `tezca_pro`→`academic`)
- Downgrade fallback: `free_member` (free tier for authenticated users)
- What production does with a purchase as of 2026-11-26 (checkout off, no webhook sent to Tezca, no trial): see [Commercial pipeline state (2026-11-26)](#commercial-pipeline-state-2026-11-26).

### Trials

- `POST /api/v1/trial/start/` — starts a trial (only `free_member` users eligible, per `trial_eligible` flag in `tiers.json`)
- `GET /api/v1/trial/status/` — returns active/expired status, days remaining
- Trial durations: `TRIAL_DURATION_NO_CC_DAYS` (default 3) and `TRIAL_DURATION_WITH_CC_DAYS` (default 21), configurable via env
- Valid trial plans: `essentials`, `academic`, `institutional` (set in `settings.TRIAL_VALID_PLANS`)
- `expire_trials` Celery task runs hourly, clears expired trial fields
- CC extension: `trial.cc_provided` Dhanam webhook event extends trial to 21 days from start
- Frontend: `TrialBadge` (countdown in Navbar), `ConversionBanner` (CTA for non-paid users), `/precios` pricing page

### AI Chat (`/preguntar`)

- `POST /api/v1/chat/preguntar/` — first-party RAG-over-corpus chat assistant (Track 2 of `docs/strategy/FEATURE_PARITY_PLAN_2026-04-27.md` §3.1).
- Four gating layers in `apps/api/chat/views.py:preguntar`: (1) `CHAT_ENABLED` env, (2) authenticated user, (3) `RequireFeature.of("chat")` (essentials+ tier), (4) daily-message budget per `chat_messages_per_day` in `tiers.json` (essentials=30, academic=100, institutional=1000, madfam=-1).
- Tezca holds **zero** OpenAI/Anthropic API keys. Every LLM call routes through Selva at `/v1` (OpenAI-compatible) per the MADFAM ECOSYSTEM convention. Configurable via `CHAT_BACKEND` (`mock` for dev/test, `selva` for production).
- RAG pipeline: ES BM25 retrieval (top-5, 800-char snippets) → system prompt with `[law_id#article_id]` citation format → Selva chat-completion → cited response with `/leyes/{id}#article-{N}` links rendered via the existing `LinkifiedArticle` component.
- Failure-tolerant: ES down → empty context, polite reply, no Selva call. Selva down → 502 to user, no budget burn.
- Usage logged to `APIUsageLog` rows tagged `endpoint='chat.preguntar'`. Budget reset is UTC 00:00.
- Operator unblocker (Track 8): Selva must provision the `tezca-selva-relay` Janua client. Spec at `docs/strategy/SELVA_ONBOARDING_TICKET_2026-04-27.md`.

### RMF (Resolución Miscelánea Fiscal)

- SAT-published annual fiscal resolution + quarterly modifications + ~31 annexes per year. Required by Karafiel's Wave-1 GTM compliance feed (Track 1 / `docs/strategy/FEATURE_PARITY_PLAN_2026-04-27.md` §3.6).
- Scraper: `apps/scraper/federal/rmf_scraper.py` (`RmfScraper` class). Requests-first against `www.sat.gob.mx`, polite 1 req/sec rate-limit, classifies anchors into annual / modification / annex documents.
- Celery task: `dataops.run_rmf_scraper` — scheduled `rmf-quarterly-scrape` (8th of Jan/Apr/Jul/Oct, 03:00). Offset from `dof-historical-quarterly` (1st of same months).
- Ingest: `python manage.py ingest_rmf --catalog data/rmf/catalog.json` upserts Law + LawVersion with `category="resolución_miscelánea_fiscal"` and `domains=["fiscal"]`.
- Karafiel's webhook subscription `domain_filter: ["fiscal"]` will receive `law.created` / `law.updated` events for these via the standard `apps/api/webhooks.py` dispatch — no Karafiel-specific code in tezca.
- **Rule-level text (2026-11-10, #293/#294):** `apps/parsers/rmf/` + `manage.py ingest_rmf_rules` parse the RMF by rule number from the pinned manifest `apps/parsers/rmf/manifests/rmf_<year>.json` (URL, DOF date, SHA-256, half-open validity) into dated LawVersions of `rmf_<year>`. `index_laws` serves rules as articles `3.13.7`, transitorios as `T-N`/`T-RK-N`. Operating guide and production constraints: `docs/runbooks/rmf-rule-ingestion.md`.
- **SAT is unreachable from the cluster:** `www.sat.gob.mx` (CloudFront) answers 504 to the production egress, so `dataops.run_rmf_scraper` finds 0 documents (now recorded as an error) and `ingest_rmf_rules --download` fails in-cluster; stage PDFs instead.
- **Tracking:** `check_dof_daily` reads all DOF editions (MAT/VES/EXT + yesterday's late ones), and the `rmf_resolucion_miscelanea_fiscal` corpus watch flags every RMF publication. The weekly `.github/workflows/sat-rmf-watch.yml` (GitHub-hosted) opens an issue when SAT lists a document the manifest lacks. `check_scraper_health` alerts on a stale or failed last run of the quarterly RMF jobs. Operator alerts no-op until `OPERATOR_ALERT_WEBHOOK_URL`/`SECRET` are set.

### Billing UI (`/cuenta/billing`)

- Customer-facing billing surface delegating to Dhanam (Track 4 / `docs/strategy/FEATURE_PARITY_PLAN_2026-04-27.md` §3.3).
- Tezca holds **zero** Stripe keys. The manage button opens `app.dhan.am/billing` (sign-in there), where the payment history is. Tezca shows no invoices of its own. Dhanam owns subscription state.
- Two display modes: `MONETIZATION_ENABLED=false` → InterestGate fallback; `MONETIZATION_ENABLED=true` → current-plan card + customer-portal CTA for paid tiers, `TierComparison` for the rest.
- `apps/api/billing_stream_consumer.py` reads the Redis stream `madfam:billing-events` (consumer group `tezca-consumers`) and only logs what it reads: those events cannot prove whose plan it is, so they never change `APIKey.tier`. Signed-in users are gated on the `tezca_tier` token claim (`apps/api/middleware/tier_permissions.py`).

### Route Conventions

- **API endpoints are English:** `/api/v1/laws/`, `/api/v1/search/`, `/api/v1/categories/`, `/api/v1/coverage/`, `/api/v1/contributions/`, `/api/v1/judicial/`, `/api/v1/trial/`, `/api/v1/billing/`, `/api/v1/chat/preguntar/`, `/api/v1/user/apikeys/`
- **Web routes are Spanish:** `/leyes/`, `/busqueda/`, `/comparar/`, `/categorias/`, `/estados/`, `/cobertura/`, `/contribuir/`, `/convocatoria/`, `/desarrolladores/`, `/grafo/`, `/preguntar/` (chat UI, follow-up PR), `/precios/`, `/bienvenida/`, `/login/`, `/cuenta/apikeys/`, `/cuenta/billing/`
- 301 redirects exist from old English web routes (`/laws/` -> `/leyes/`)

### Domain Taxonomy

- `Law.category` stores document type: `ley`, `acuerdo`, `reglamento`, `decreto`, `codigo`, `constitucion`, `resolución_miscelánea_fiscal` (RMF), etc.
- `Law.domains` (JSONField, list of strings) stores legal branch classification: `labor`, `fiscal`, `criminal`, `civil`, `commercial`, `administrative`, `constitutional`, `environmental`, `health`, `education`
- A law can belong to multiple domains (e.g. `["labor", "administrative"]`)
- `classify_law_domains` management command populates `domains` via keyword matching against `Law.name`
- `DOMAIN_MAP` in `constants.py` maps composite domains (e.g. `manufacturing`, `customs`) to lists of base domains for filtering
- Domain filtering (`?domain=labor`) checks both `Law.domains` (JSONField) and `Law.category` (fallback for unclassified laws)
- ES index includes `domains` keyword field on both `laws` and `articles` indices
- Webhook `domain_filter` matches against the `domains` array in event payloads

### Elasticsearch

- Singleton client in `apps/api/config.py` (`es_client`)
- Index name: `articles` (constant `INDEX_NAME`), also aliased via `INDEX_ALIAS`
- ES 8.17, timeout 30s, 3 retries, 10 connections per node
- Always use `es_client` from config, never instantiate a new client
- **Alias strategy**: `articles` is an alias pointing to a versioned concrete index (`articles_v{timestamp}`). Zero-downtime reindex via `index_laws --reindex` creates a new versioned index, indexes into it, then atomically swaps the alias. One-time migration from concrete to alias via `manage_es_alias --migrate` or `index_laws --migrate-alias`
- **Alias management**: `python manage.py manage_es_alias --status|--migrate|--rollback INDEX|--cleanup`
- **Production state (2026-11-10):** `articles` → `articles_v20261110` (migrated from a concrete index by server-side `_reindex` + one atomic `update_aliases`). Dynamic mapping had made `status`, `law_type` and `domains` `text`, which broke every `/search/` aggregation. Rollback copy: `articles_backup_20261110`. `index_laws --reindex` copies the **current** index's mappings, not `_create_indices`, so a drifted mapping survives it; check `get_field_mapping` after in-place indexing that adds fields.
- **Graceful degradation**: When ES is unavailable, `law_articles` and `law_stats` return HTTP 200 with `degraded: true` and empty/partial data instead of 500. Frontend shows an "articles unavailable" banner via `articlesDegraded` state in `LawDetail.tsx`.
- **Search relevance**: `function_score` with Gaussian decay on `publication_date` (5-year half-life, 1-year offset) applied on relevance sort only. Laws stored as `abrogada` or `derogada` keep 0.3 of their score (`REPEALED_SCORE_FACTOR`, measured with 13 real searches), so the law that took their place comes first; each result carries `status`, and the site marks it. `match_phrase` should clauses boost exact phrase matches in `text` (3.0) and `law_name` (5.0). Zero-result rescue retries with `fuzziness: "2"` and `minimum_should_match: "50%"` when first query returns 0 hits.
- **Search limits and filters**: Elasticsearch reads the first 10,000 results (`SEARCH_RESULT_WINDOW`); a page past them answers 400 with the reason. `state` reads any spelling of a state's name and matches the stored `state`; municipal laws are stored without one. `category` also reads the Spanish branch names (`laboral` → `labor`). The facets count only what the search looked at, so the site shows no number beside a choice that a filter left out.
- **Search page**: the address is the one record of what is searched (`apps/web/app/busqueda/page.tsx`). Each address makes one request. At the request limit the page says that the search was not made, with the wait that the API gives in `Retry-After`; never «No se encontraron resultados».
- **Synonyms**: 52 synonym pairs in `spanish_legal_synonyms` filter covering legal terminology, procedural, constitutional, commercial, tax, and administrative domains. Changes require `--reindex`.

### Quality Quarantine

- `LawVersion.quality_grade` (A-F) and `quality_score` (0-100) populated by parser pipeline
- Pipeline gate (Stage 4.5): D/F grades are quarantined — `result.success = False`, XML preserved for review
- `QUALITY_QUARANTINE_GRADES` setting (env var, default `D,F`) controls which grades are blocked
- `index_laws` excludes quarantined laws by default; `--include-quarantined` overrides
- Law detail API exposes `grade`/`score` from latest version
- Admin endpoint `GET /api/v1/admin/quarantined/` lists quarantined laws (protected)
- Admin endpoint `GET /api/v1/admin/task-health/` returns per-operation scraper health: last_run, run_count, success_rate, staleness detection (protected)

### Celery

- Broker and result backend: Redis
- **Bajo pruebas NO hay broker.** `apps/indigo/settings.py` detecta pytest /
  `manage.py test` (`RUNNING_TESTS`) y fija `CELERY_TASK_ALWAYS_EAGER`,
  `CELERY_TASK_EAGER_PROPAGATES` y un broker `memory://`, así que un `.delay()`
  corre en el mismo proceso y la suite da el mismo resultado haya o no un Redis
  escuchando (era la causa del flake de `test_corpus_watch` del 2026-09-06).
  Para probar el ENCOLADO en vez de la ejecución, usa el fixture
  `celery_eager_off` de `tests/conftest.py`. La compuerta está en
  `tests/test_celery_eager_under_pytest.py`.
- Beat scheduler: `django_celery_beat.schedulers:DatabaseScheduler`
- Scheduled tasks defined in `apps/indigo/settings.py` (`CELERY_BEAT_SCHEDULE`)
- Worker concurrency: 4
- 23 scheduled tasks: health checks (daily/weekly), staleness detection, DOF daily, treaty/NOM/CONAMER scraping, coverage reports, parser pipeline (weekly), `state-guerrero-monthly` and `state-nuevo-leon-monthly` (monthly state scraping), `scjn-weekly-scrape` (SCJN judicial corpus, Sunday midnight), `scjn-playwright-weekly` (Saturday 22:00), `conamer-playwright-weekly` (Friday 23:00), `ojn-recovery-monthly` (10th), `wayback-recovery-monthly` (20th), `dof-historical-quarterly` (Jan/Apr/Jul/Oct), `check-scraper-health-daily` (daily 08:00, logs stale/failing scrapers), `nom-monthly-full` (15th, full-agency NOM scan with `priority_only=False`), `judicial-ingest-weekly` (Sunday 02:00, auto-ingests SCJN batches), `classify-domains-weekly` (Monday 05:30, classifies new laws into legal domains)

### Storage

- `apps/api/storage.py` -- `StorageBackend` abstraction (local filesystem or Cloudflare R2)
- Controlled by `STORAGE_BACKEND` env var (`local` or `r2`)
- boto3 is an optional dependency (`poetry install -E r2`)
- `apps/api/utils/paths.py` -- `read_data_content()`, `data_exists()`, `read_metadata_json()` provide R2 fallback for all data reads
- R2 fallback pattern: try local filesystem first → fall back to R2 via `read_data_content()`. Used by:
  - `law_views.py::_load_universe_registry()` — coverage stats (TTL-cached 5 min)
  - All ingestion management commands (`index_laws`, `ingest_state_laws`, etc.)
  - `coverage_dashboard.py::_load_json()` — all 7 JSON reads in coverage dashboard

---

## Design Tokens and Conventions

### UI Components

All UI primitives come from `@tezca/ui` (Card, Badge, Button, etc.). Import from `@tezca/ui`, not from raw radix or shadcn directly.

### Tier-Gating Components

- **`TierGate`** — Conditional upgrade prompt based on user tier. 4 variants: `inline` (compact banner), `overlay` (blur backdrop), `card` (standalone with benefits), `toast` (slide-in for rate limits). Supports countdown timer, i18n, and dismiss. Replaces the deprecated `UpgradeBanner`.
- **`TierComparison`** — Feature comparison table across Community/Essentials/Academic/Institutional tiers. Desktop table + mobile stacked cards. Use `compact` prop for inline usage.
- **`ConversionBanner`** — CTA banner for non-paid users. Self-hides via `hasPaidAccess(tier)`. Placed on homepage and law detail (after RelatedLaws). Tracks `conversion_banner.viewed` on mount and `conversion_banner.cta_clicked` on CTA.
- **`GraphTierMessage`** — Institutional tier messaging for graph page. Shows `InterestGate` (pre-monetization) or `TierGate` (monetization enabled) for non-institutional users. Tracks `graph_tier_message.shown`.
- **`DevApiCta`** — API access CTA for developer docs page. Shows for unauthenticated or unpaid users. Tracks `dev_docs.cta_clicked`.
- **`LinkifiedArticle`** — Cross-references are loaded in batch by `ArticleViewer` via `useBatchCrossRefs` hook (eliminates N+1). Individual articles receive refs via `preloadedRefs` prop. The `crossRefsDisabled` prop defaults to `false` when batch refs are available. Use the batch endpoint (`POST /api/v1/laws/{law_id}/articles/references/batch/`) for custom integrations.
- **`JsonLd`** — Shared component for injecting `<script type="application/ld+json">` structured data. Used for BreadcrumbList (9 pages), FAQPage (`/precios`), Dataset (`/cobertura`), and CollectionPage (`/categorias/[category]`).

### Colors

Use semantic Tailwind classes, never raw color values:

```
bg-muted              text-muted-foreground
bg-destructive/10     text-destructive
bg-primary            text-primary-foreground
```

Do NOT use `bg-red-500`, `text-gray-600`, or any raw Tailwind color.

### Error Displays

```tsx
<div className="bg-destructive/10 text-destructive">Error message</div>
```

### Text Size

Minimum text size is `text-xs` (12px). Never use `text-[10px]` or smaller.

### Spanish Language

Spanish accents are required in all user-facing text:

- articulo -> articulo (wrong), use "articulo" only in code identifiers
- User-facing: articulo, pagina, busqueda, termino, publicacion

### Admin Components

Presentational components in `apps/admin` should NOT have `'use client'` unless they use React hooks or event handlers.

### Admin host and search engines

`admin.tezca.mx` stays out of search engines; `tezca.mx` (`apps/web`) stays indexable. Two pieces work together:

- `apps/admin/next.config.mjs` sends `X-Robots-Tag: noindex, nofollow` on every response, with no Host condition, because the admin image serves only that host. Do not point an indexable host at it (`tests/test_web_runtime_manifests.py` fails if `enclii.yaml` does).
- `apps/admin/app/robots.txt` leaves `User-agent: *` open and closes nine AI crawlers. Do not add `Disallow: /` for `*`: a crawler that cannot fetch a page never reads the header, and the bare address stays listed. `/robots.txt` is a public route in `apps/admin/middleware.ts`. Cloudflare puts its own managed block above this file on the live host.

Tests: `apps/admin/__tests__/lib/search-indexing.test.ts`. Check after a deploy: `curl -sI https://admin.tezca.mx/ | grep -i x-robots-tag`.

---

## Internationalization (i18n)

Trilingual support: Spanish (es), English (en), Classical Nahuatl (nah).

```typescript
type Lang = 'es' | 'en' | 'nah';
```

- `useLang()` hook provides current language
- Content objects use `Record<Lang, string>` pattern
- `LOCALE_MAP` in `LanguageContext.tsx` for lookups (replaces ternaries)
- A page drawn on the server asks `pageLang(searchParams)` (`lib/page-lang.ts`): the address (`?lang=`), then the cookie `preferred-lang`, then Spanish. `components/LanguageSync.tsx` keeps that cookie and asks for the page again when a reader changes the language. `__tests__/lib/page-lang.test.ts` fails on a page that picks its language any other way
- `layout.tsx` includes `"latin-ext"` font subset for Nahuatl macrons

---

## Key Files

| File | Purpose |
|------|---------|
| `apps/api/config.py` | ES_HOST, INDEX_NAME, es_client singleton |
| `apps/api/constants.py` | KNOWN_STATES (32 states), DOMAIN_MAP (generic + SCIAN 2023-aligned + consumer-facing: training, customs, safety). Used for composite domain expansion (e.g. `manufacturing` → `["labor", "administrative", "commercial"]`). The `Law.domains` JSONField is the canonical source for legal branch classification; `Law.category` stores document type (`ley`, `acuerdo`, `reglamento`, etc.) |
| `apps/api/management/commands/provision_api_key.py` | CLI API key provisioning |
| `apps/api/management/commands/subscribe_webhook.py` | Webhook subscription with a secret read from the environment and never printed; `resend_law_version.py` sends it a real message |
| `apps/api/middleware/admin_permission.py` | `IsTezcaAdmin` permission (JWT `is_admin` claim or user ID allow-list) |
| `apps/api/tier_permissions.py` | Single source of truth for tier naming, ranking, format access, rate limits. Re-exports `RequireTier`, `RequireFeature`, `check_feature`, `get_effective_tier` from middleware |
| `apps/api/middleware/tier_permissions.py` | `RequireTier` (rank-based), `RequireFeature` (feature-flag-based), `get_effective_tier()` (self-hosted cap) |
| `apps/api/tiers.json` | Feature flags and limits per tier (loaded by tier_permissions) |
| `apps/api/tier_throttles.py` | Rate limiting by tier (imports from tier_permissions) |
| `apps/api/billing_views.py` | Dhanam billing webhook receiver: signature, response codes |
| `apps/api/subscriptions.py` | What a paid plan does to a person's keys: proof, order, exits, the tier of a new key |
| `apps/api/trial_views.py` | Trial start/status endpoints, duration constants from settings |
| `apps/web/lib/billing.ts` | Checkout URL builders (`getCheckoutUrl`, `hasPaidAccess`) |
| `apps/web/lib/pricing.ts` | Pricing constants (PRICING, PROMO) for frontend tier cards |
| `apps/api/utils/url_validation.py` | Webhook SSRF protection — validates URLs against private/reserved IPs |
| `apps/api/storage.py` | StorageBackend (local + R2) |
| `apps/api/export_views.py` | PDF/TXT/LaTeX/DOCX/EPUB/JSON export |
| `apps/api/article_order.py` | The order of a law's articles (1o, 7-Bis, 30-Ter, 30-Quáter, `T-…` last). The index stores no position and sorts ids as text, so the article list and the exports sort with it. `GET /laws/<id>/articles/` gives 500 articles a page; for a law of more than one page it also gives `article_ids`, every id in that order, so a reader knows which page holds an article without asking for the others |
| `apps/api/graph_views.py` | Law graph API (ego graph + global overview + public showcase for Sigma.js) |
| `apps/api/export_throttles.py` | Export-specific rate limits by tier (imports from tier_permissions) |
| `apps/api/models.py` | Law, Article, ExportLog, AcquisitionLog, Contribution, JudicialRecord, FeatureInterest (with wishlist field) |
| `apps/api/interest_views.py` | Feature interest capture endpoint (`POST /api/v1/interest/`) — email + feature_key + wishlist collection before monetization. `ALLOWED_FEATURES` includes `early_access` for pre-monetization waitlist |
| `apps/api/user_apikey_views.py` | Self-serve API key CRUD (`GET/POST /api/v1/user/apikeys/`, `PATCH ./<prefix>/`, `DELETE ./<prefix>/revoke/`) — tier-inherited, max 5 keys |
| `apps/api/crm_sync.py` | CRM webhook dispatch — sends interest.created and newsletter.subscribed events to phynd-crm (no-ops when CRM_WEBHOOK_URL not set) |
| `apps/indigo/settings.py` | Django settings, Celery Beat schedule |
| `apps/web/lib/config.ts` | API_BASE_URL, INTERNAL_API_URL |
| `apps/api/law_index_views.py` | `GET /api/v1/law-index/`: every law id with its `updated_at` (UTC) in one response, `[official_id, updated_at]` pairs ordered by id. `GET /api/v1/law-heads/`: the same inventory with each law's name, short name, tier, category, state, status and source; each row follows the response's `fields`, so a reader maps by name. Each rendered body is cached 1 h (`law-index:v1`, `law-heads:v1`); the tier throttle is replaced by its own limit, 30 requests an hour per client IP (`LawIndexThrottle`). Tests: `tests/api/test_law_index_views.py` |
| `apps/web/lib/sitemap-laws.ts` | Law inventory for `/sitemap.xml` (rendered per request). Each refresh first asks `/law-index/` (one request; its dates become each law page's `lastModified`). If that fails it falls back to reading `/laws/` in the background, one page at a time, waiting out `429 Retry-After` (capped at 65 s): the API's anonymous limit (10/min, 100/h per client) makes a full read of 30,000+ laws take over an hour. A request waits at most 15 s; before the first complete read (new pod) it lists the laws read so far and logs an error with the missing count, never a 5xx. The complete list is kept in memory 24 h, then served stale while it refreshes |
| `apps/web/lib/law-heads.ts` | Every law's head (name, tier, category, state, status, source) in memory, for `app/leyes/[id]`: title, description, canonical address, Open Graph tags, JSON-LD and the preview picture. One request to `/law-heads/` inside the cluster fills it; it is served 1 h, then stale while it refreshes; a failed refresh keeps the last copy. An id it does not hold is asked for once at `/laws/<id>/` and remembered 10 min. Three answers, kept apart: `found`; `missing` (only a 404 from the API), which renders the not-found page; `unknown`, which renders the site's title with the page's own canonical address and never «not found». Before 2026-12-24 the page asked `/laws/<id>/` per render, was throttled, and rendered «Ley no encontrada» with the home page as canonical for nearly every law. Tests: `apps/web/__tests__/lib/law-heads.test.ts`, `apps/web/__tests__/app/leyes/law-page-head.test.tsx` |
| `apps/web/lib/law-text.ts`, `apps/web/components/laws/ServedLawText.tsx` | A law's text in the page as served, for `app/leyes/[id]`. The server asks `/laws/<id>/articles/` on the visitor's behalf (`X-Forwarded-For` with the visitor's address, from `CF-Connecting-IP` or the rightmost public hop; never a value as written), waits at most 3.5 s, and keeps what it read 1 h in memory: at most 12 million characters in all, least recently read first out; a failed refresh serves the copy held. At most 600,000 characters of a law go in the page; a longer law is marked incomplete and the browser fetches it as before. `LawDetail` shows the text at once, laid out as `ArticleViewer` lays an article out, in place of the loading placeholders; when the copy is complete it does not ask for the articles again; when the reader's tools cannot load, the text stays on screen. With no text read, the page is served with the law's name as before. Before 2026-12-25 no law page carried one article as served. A visitor or crawler over its allowance for laws not in memory still gets those pages without the text; a service identity for the web server (the `internal` tier) would lift that and needs a credential. Tests: `apps/web/__tests__/lib/law-text.test.ts`, `__tests__/app/leyes/law-page-text.test.tsx`, `__tests__/components/laws/ServedLawText.test.tsx`, `__tests__/components/laws/LawDetail.test.tsx`; the CI job «Web image, run like the pod» reads the served text from the built image |
| `apps/web/lib/law-pages.ts`, `apps/web/hooks/useLaterPages.ts`, `apps/web/components/laws/FoldedArticles.tsx` | The articles of a law after its first 500, for `app/leyes/[id]`. They are asked for one page at a time and only when wanted, because an anonymous reader has 10 requests a minute for the whole page: a link or a hash `#article-<id>` loads the page that holds the article and lands on it; the table of contents lists every id and does the same; otherwise the pages stay folded behind one button each, and a page that could not be read says so and can be asked for again. `ArticleViewer` holds the article in place while the cross-references make the text above it taller, until the reader scrolls, clicks or types. Before `article_ids`, a link to an article past the 500th opened at the top of the law. Tests: `apps/web/__tests__/lib/law-pages.test.ts`, `__tests__/components/laws/LawDetail.long-law.test.tsx` |
| `apps/web/middleware.ts`, `apps/web/lib/law-route.ts` | A law that does not exist answers HTTP 404, decided in the middleware before any page renders, from `lookupLawHead` (its own copy of the inventory): `found` goes on to the page; `missing` is rewritten to a path nothing matches, so Next answers 404 with `app/not-found.tsx`; `unknown` goes on and never 404s. The page cannot do it: `loading.tsx` at the root and on the route make it stream, and a streamed response has sent 200 before `notFound()` runs (measured 2026-12-24: 200 with `noindex`). The root layout declares no canonical address, because every page under it would inherit it; the home page declares its own in `app/page.tsx`. States and categories follow the same rule: `lib/states.ts` knows the 32 states, and a category is looked up in the API's list and passes when that list cannot be read. Tests: `apps/web/__tests__/middleware.test.ts`, `__tests__/lib/law-route.test.ts`, `__tests__/app/canonical-inheritance.test.tsx` |
| `apps/web/lib/categories.ts` | The seven legal areas with a page, and the English names the API files their laws under (`laboral` → `labor`). Ask the API with `apiCategoryNames(slug)`, never with the Spanish slug. The middleware imports it, so no Node module may be imported there |
| `apps/web/lib/privacy-notice.ts`, `apps/web/components/privacy/` | The privacy notice (`/privacidad`) and the short notice under every form that takes personal data (`FormNotice`). The words are approved one by one: a test holds a hash for each language. A change of wording, a new kind of data or a new service that receives it needs the owner's approval, a new version and a new date first. A new form gets a `FormNotice` |
| `apps/web/lib/shared-read.ts` | `readShared(path)`: an API answer that is the same for every reader, asked for while a page is served and kept an hour in memory. It carries the reader's address in `X-Forwarded-For`, as law pages do; without it all readers share the allowance of one. A failed refresh keeps the last answer |
| `apps/web/lib/law-labels.ts` | The one list of Spanish words for what the API's `category` and `tier` columns hold. `category` carries raw keys in two vocabularies: the kind of instrument keyed in Spanish (`ley`, `norma_oficial_mexicana`) and, for some federal laws, the subject keyed in English (`constitutional`, `intellectual_property`). A law's preview picture and its meta description print words from here, never the key; a value that says nothing (`uncategorized`, `unknown`, `otros`) shows nothing; a value the list does not know is spelled out from its key. The test pins the 40 values the inventory held on 2026-12-24. The law page's own badges (`components/laws/LawHeader.tsx`, `RelatedLaws.tsx`) still print the raw key in every language. Tests: `apps/web/__tests__/lib/law-labels.test.ts`, `__tests__/app/leyes/law-picture.test.tsx` |
| `apps/web/lib/calendar-date.ts` | Prints the days the API sends as `YYYY-MM-DD` (published, in force from and until) as the day that was sent. `new Date('2024-04-01')` is midnight in Greenwich, so `toLocaleDateString` alone shows the day before anywhere in Mexico; until 2027-01-01 every law page, search result and copied citation did. Use `formatCalendarDate` and `calendarYear` for such a day; a moment (`created_at`, `last_verified`) keeps the reader's zone. `isDatedByReform` reads the note `apps/ingestion/db_saver.py` writes, so the law page says «Última reforma» when the date is a reform's. CI runs on UTC, which hides the fault: a test that checks a printed day calls `useMexicoTime()` (`apps/web/__tests__/helpers/mexico-time.ts`). Tests: `apps/web/__tests__/lib/calendar-date.test.ts` |
| `scripts/ci/web-image-smoke.sh` | CI job «Web image, run like the pod»: builds the web image as the deploy does and runs it under the pod's limits (read-only root, 512 MB, half a CPU, the image's user, a network with no way out), twice. With no API to reach: a law page and its preview picture are still served and nothing answers 404. Beside a stub API (Node, run from the same image): a listed law has its own name and a PNG picture, a law missing from the inventory but known to the API is found, and a law that does not exist answers HTTP 404 with `noindex` and no canonical address. Bodies are read whole, because a picture that fails while it streams has a good status. Added after every law's picture had answered 502 since 2026-03-17 (a `<div>` with two children and no `display`, which the renderer refuses) with no test drawing it; the unit test that now draws it is `apps/web/__tests__/app/leyes/law-picture.test.tsx` |
| `apps/web/lib/auth-token.ts` | Shared Janua auth token retrieval utility |
| `apps/web/components/providers/AuthContext.tsx` | Janua JWT auth state |
| `apps/web/components/TierGate.tsx` | Tier-gating upgrade prompts (4 variants, i18n, countdown) |
| `apps/web/components/InterestGate.tsx` | Pre-monetization interest-capture component (4 variants, email form, wishlist, i18n). Shown when `MONETIZATION_ENABLED=false`. Fires `funnel.premium_interest` for `early_access` feature |
| `apps/web/app/bienvenida/page.tsx` | UTM-aware landing page for social media traffic. Reads `utm_campaign`. Newsletter signup → CRM dispatch. Account CTA after subscription. |
| `apps/web/app/login/page.tsx` | Login/signup page — renders Janua SignIn/SignUp with redirect support |
| `apps/web/app/cuenta/page.tsx` | Account page — profile card, quick links (bookmarks, notes, alerts, API keys), tier comparison |
| `apps/web/app/cuenta/apikeys/page.tsx` | Self-serve API key management — list, create, copy secret, revoke. InterestGate for anon |
| `apps/web/lib/feature-labels.ts` | Feature key → i18n display labels for InterestGate |
| `apps/web/components/TierComparison.tsx` | Tier feature comparison table |
| `apps/web/contexts/LanguageContext.tsx` | i18n with LOCALE_MAP |
| `apps/web/lib/sentry.ts` | Sentry init + `captureError()` (conditional on `@sentry/nextjs`) |
| `apps/web/components/ErrorBoundary.tsx` | Class-based error boundary (wraps layout children), reports to Sentry |
| `apps/web/components/RouteError.tsx` | Shared i18n route error component (used by 20 route `error.tsx` files) |
| `apps/web/app/global-error.tsx` | Layout-level catch-all (raw styles, Sentry) |
| `apps/api/management/commands/spot_check.py` | Data integrity spot-check (samples laws, traces DB→file→ES→API) |
| `apps/parsers/akn_generator_v2.py` | Law text → AKN XML: headings, articles and transitorios in printed order, so each article hangs from its own title and chapter. Its helpers for what opens an article are in `article_headings.py`; the patterns are in `patterns/articles.py` and `patterns/structure.py` |
| `apps/parsers/error_tracker.py` | ErrorTracker + ErrorRecord for pipeline error logging |
| `apps/parsers/pipeline.py` | Ingestion pipeline (Download→Extract→Parse→Validate→Quality→Quarantine) with ErrorTracker |
| `apps/ingestion/db_saver.py` | DatabaseSaver — persists law versions with quality metrics to Django DB |
| `apps/api/management/commands/retry_failed_non_leg.py` | Retry failed non-leg state law downloads |
| `apps/api/management/commands/backfill_quality_scores.py` | Backfill quality_grade/quality_score for existing LawVersion records |
| `apps/api/management/commands/classify_law_domains.py` | Keyword-based domain classification for Law.domains JSONField |
| `apps/api/management/commands/backfill_cross_references.py` | Cross-reference detection backfill for existing laws |
| `apps/api/management/commands/verify_dof_health.py` | DOF daily task health report (last N days, optional `--run-now`) |
| `apps/scraper/state/guerrero.py` | Guerrero state congress scraper |
| `apps/scraper/state/nuevo_leon.py` | Nuevo Leon state congress scraper |
| `apps/scraper/state/aguascalientes.py` | Aguascalientes state congress scraper (Wave 1A — `congresoags.gob.mx`) |
| `apps/scraper/state/hidalgo.py` | Hidalgo state congress scraper (Wave 1A — `congreso-hidalgo.gob.mx`) |
| `apps/scraper/state/morelos.py` | Morelos state congress scraper (Wave 1A — `congresomorelos.gob.mx`) |
| `apps/scraper/state/yucatan.py` | Yucatán state congress scraper (Wave 1A — `congresoyucatan.gob.mx`) |
| `apps/scraper/federal/rmf_scraper.py` | SAT Resolución Miscelánea Fiscal scraper (annual + quarterly mods + annexes; tags `domains=["fiscal"]` for Karafiel webhook fanout) |
| `apps/api/management/commands/ingest_rmf.py` | Upserts RMF catalog into `Law` + `LawVersion` (sister to `ingest_non_legislative_laws`) |
| `apps/parsers/rmf/` | RMF rule-by-rule parser: styled PDF lines (`lines.py`), pure segmenter (`segmenter.py`), AKN writer (`akn.py`), pinned source manifests (`manifests/`) |
| `apps/api/management/commands/ingest_rmf_rules.py` | Hash-verified RMF ingest → dated LawVersions + AKN (R2-synced); see `docs/runbooks/rmf-rule-ingestion.md` |
| `apps/parsers/dof_acuerdo.py` | Reads an «acuerdo» of the DOF into articles, word for word. An article opens only with the next number of its series, so quoted articles stay inside the one that quotes them; `problems()` says what was lost |
| `apps/api/management/commands/ingest_stps_acuerdos.py` | Loads the four STPS agreements on training pinned in `apps/scraper/federal/stps_acuerdos.py` (articles and fingerprint of the text); see `docs/runbooks/stps-training-agreements.md` |
| `apps/api/management/commands/remove_law_id.py` | Takes a retired or wrongly named law id out of Postgres and Elasticsearch, and moves what was attached to the kept id. Dry run by default; `--apply` needs `LOCAL_LEGAL_DATA_OPS=yes`; see `docs/runbooks/registry-law-identity.md` |
| `apps/api/management/commands/load_law_texts.py` | Gives a text to laws that serve no numbered article (a name only, or only transitorios), from a zip of `<law_id>.txt` in storage. Dry run by default; `--apply` needs `LOCAL_LEGAL_DATA_OPS=yes`; `--undo` puts back what was there; `--replace-articles` only for the 25 records the runbook lists; see `docs/runbooks/state-laws-without-text.md` |
| `apps/api/law_dates.py` | 2023-01-01 is the filler of laws without a date. Anything that leaves the API passes the date through `known_publication_date`; ingests write versions with `get_or_create_version` |
| `apps/api/management/commands/load_law_dates.py` | Real dates and «abrogada» for state laws, from the collector's `manifest.jsonl`. Dry run by default; `--apply` needs `LOCAL_LEGAL_DATA_OPS=yes`. Runbook: `docs/runbooks/state-law-dates.md` |
| `scripts/check_sat_rmf_compilations.py` | SAT RMF page vs manifest; run weekly off-cluster by `.github/workflows/sat-rmf-watch.yml` |
| `scripts/check_registry_index.py` | `data/law_registry.json` vs the Chamber's index and its list of abrogated laws: new, moved and abrogated laws, publication dates. Run weekly off-cluster by `.github/workflows/registry-index-watch.yml`, which opens an issue; never edits the registry |
| `apps/api/chat/__init__.py` | First-party AI assistant package — exports `SelvaClient`, `MockSelvaClient`, `get_selva_client()` |
| `apps/api/chat/selva_client.py` | OpenAI-compatible HTTP client + mock; selected via `CHAT_BACKEND` env. Tezca holds zero LLM API keys |
| `apps/api/chat/retriever.py` | RAG retrieval over articles ES index; builds system prompt with `[law_id#article_id]` citation format |
| `apps/api/chat/views.py` | `POST /api/v1/chat/preguntar/` view with 4 gating layers (CHAT_ENABLED → auth → RequireFeature("chat") → daily budget) |
| `apps/api/billing_stream_consumer.py` | Redis Streams consumer for `madfam:billing-events` (log only, never changes a key) |
| `apps/web/app/cuenta/billing/page.tsx` | Customer-facing billing page — current plan + Dhanam-delegated portal CTA. Two modes via `MONETIZATION_ENABLED` |
| `packages/mcp-server/main.py` | MCP server entry point (FastMCP + uvicorn) |
| `packages/mcp-server/tools/` | 16 MCP tools proxying REST API |
| `apps/api/es_index_manager.py` | ES alias management (zero-downtime reindex) |
| `apps/api/management/commands/manage_es_alias.py` | CLI for ES alias status/migrate/rollback/cleanup |
| `apps/web/hooks/useBatchCrossRefs.ts` | Batch cross-reference fetching hook (eliminates N+1) |
| `apps/web/components/graph/graphConstants.ts` | Graph color modes, category/tier colors, sizing helpers |
| `apps/web/components/graph/GraphSearch.tsx` | Node search with autocomplete and camera animation |
| `apps/web/components/graph/GraphFilters.tsx` | Category filter pills for graph visualization |
| `apps/web/components/graph/GraphStats.tsx` | Collapsible graph statistics panel |
| `apps/web/components/graph/GraphTierMessage.tsx` | Institutional tier messaging for graph page (InterestGate or TierGate) |
| `apps/web/components/graph/useGraphExport.ts` | PNG export via Sigma canvas compositing |
| `apps/web/components/DevApiCta.tsx` | Developer docs API access CTA for non-paid users |
| `apps/scraper/playwright_base.py` | Shared Playwright ABC for browser-automated scrapers |
| `apps/scraper/judicial/scjn_playwright.py` | SJF browser scraper (Playwright, 4 extraction strategies + detail page enrichment) |
| `scripts/scraping/ojn_multipath_recovery.py` | OJN 3-path waterfall recovery for failed downloads (partial result persistence) |
| `scripts/scraping/fetch_state_source_text.py` | Text of state laws from the OJN site by law id, off-cluster, two connections; first step of `docs/runbooks/state-laws-without-text.md` |
| `scripts/scraping/build_state_text_archive.py` | Zip of those texts for `load_law_texts`, with people's RFC, CURP, voter key and NSS replaced by notes (owner's ruling, 2027-01-01). Never zip the texts by hand |
| `scripts/scraping/wayback_bulk_recovery.py` | CDX API bulk mining for dead legal domains |
| `scripts/scraping/dof_historical_scan.py` | DOF 2000-2026 scan for gap-filling + NOM detection + checkpointing + cross-reference |
| `scripts/scraping/probe_datos_gob.py` | datos.gob.mx CKAN API probe, resource download, and legal relevance assessment |
| `scripts/utils/audit_silent_excepts.py` | AST-based scanner that fails CI on `except Exception: pass`-style swallows missing `# noqa: BLE001` |
| `scripts/utils/audit_file_sizes.py` | File-size audit with allowlist; fails CI on files >800 LOC outside the allowlist |
| `scripts/utils/capture_tls_fingerprint.py` | Captures leaf-cert SHA-256 fingerprint for `HOST_FINGERPRINTS` pinning |
| `apps/scraper/http.py` | Two-layer TLS trust: `HOST_FINGERPRINTS` (pinned) + `INSECURE_HOSTS` (verify=False fallback). `_FingerprintPinnedAdapter` validates leaf cert via urllib3 `assert_fingerprint`. |
| `apps/api/search_views.py` | Full-text search with function_score recency boost, phrase matching, zero-result rescue |
| `apps/api/admin_views.py` | Admin endpoints: metrics, jobs, config, pipeline, coverage, quarantine, task-health |
| `apps/web/components/JsonLd.tsx` | Shared JSON-LD structured data component (used across 10+ pages) |

---

## Common Gotchas

1. **ES_HOST outside Docker:** Must set `ES_HOST=http://localhost:9200`. The default (`http://elasticsearch:9200`) only resolves inside Docker Compose.

2. **NPM private packages:** `.npmrc` needs `NPM_MADFAM_TOKEN` for `@janua/*` and `@tezca/*` scoped packages. Without it, `npm install` fails.

3. **Lockfile integrity errors:** If `npm ci` fails on integrity hash, run `npm cache clean --force` then `npm install` to regenerate `package-lock.json`.

4. **`Map` icon collision:** `Map` from `lucide-react` shadows the global `Map` constructor. Always import as `MapIcon`.

5. **Optional Python deps:** These are not installed by default and will cause `ImportError` if missing:
   - WeasyPrint: `poetry install -E pdf`. It is 70.0 (`^70.0`) and needs Pango ≥ 1.44 on the host. The API image's runtime stage installs it. Keep `weasyprint` and `pydyf` moving together: 62.3 with pydyf 0.12 broke `write_pdf()` (PDF export 500s) until #263. CI never imports WeasyPrint, so after a bump run the manual render check in `docs/guides/TESTING_STRATEGY.md` ("PDF export rendering").
   - pytesseract + pdf2image: `poetry install -E ocr`
   - boto3: `poetry install -E r2`
   - python-docx, ebooklib, jinja2: `poetry install -E export`

6. **Black version:** Always use `poetry run black` (not system black) to match the version pinned in `poetry.lock` (26.x).

7. **Poetry lockfile:** Always run `poetry lock` after changing `pyproject.toml` deps before committing.

8. **ESLint JSX rule:** No JSX inside try/catch blocks. Build data in the try block, return JSX outside.

9. **Admin `'use client'`:** Only add the directive to admin components that actually use hooks or event handlers. Presentational components should be server components.

10. **Test mocks:** Admin tests mock `@tezca/ui` and `next/link` inline via `vi.mock()`. When adding fields to shared types, update these mocks.

11. **`@janua/*` transpiling:** `@janua/ui` and `@janua/nextjs` must be listed in `transpilePackages` in `next.config.ts`. Without this, Turbopack fails with "Unknown module type" on their TypeScript source.

12. **ES ICU plugin:** The default ES Docker image does not include `analysis-icu`. Use `asciifolding` (built-in) instead of `icu_folding` for accent normalization.

13. **`@types/react` lockfile dedup:** The monorepo can end up with multiple `@types/react` versions (e.g. 19.2.10 in workspaces, 19.2.14 at root), causing Radix component type errors (`Key` type mismatch). Fix by removing nested `node_modules/@types/react` entries from `package-lock.json` and running `npm install`.

14. **Signed-in pages:** `app/cuenta/layout.tsx` guards everything under `/cuenta` with `RequireSignIn` (`apps/web/components/RequireSignIn.tsx`); pages add no guard of their own. Who is signed in comes from `useAuth()` and `apps/web/lib/session.ts`, never from `@janua/nextjs`: its password form gives a token for another audience, which Tezca's API refuses. Signing in goes through `/api/auth/sso` (`docs/AUTH.md`, «Web App»). Read any return address through `safeReturnPath` (`apps/web/lib/return-path.ts`).

14a. **Never render `@janua/nextjs`'s `JanuaProvider` directly.** Use the app wrapper (`apps/web/lib/janua.tsx`, `apps/admin/lib/auth.tsx`). In the web app only the sign-up form needs it, so it goes around that form and not around every page. It builds the server-side client with `autoRefreshTokens: false`, because `@janua/typescript-sdk` 0.1.x leaks a never-cleared 60 s interval per `JanuaClient` and the provider builds one per server render (tezca-web OOM-restarted every 20–46 h until 2026-11). The decision must stay in the `'use client'` module: the root layout is a server component, where `typeof window` is always `undefined`. Remove the guard after bumping to `@janua/typescript-sdk` 0.1.5 (the characterisation test in `__tests__/lib/janua-config.test.ts` fails then). Details: `docs/deployment/PRODUCTION_DEPLOYMENT.md` Gotcha 14.

15. **`_protected()` sets class attrs directly:** DRF's `authentication_classes`/`permission_classes` decorators from `rest_framework.decorators` set attributes on the function, not on the `WrappedAPIView` class, so they have no effect when applied after `@api_view`. `_protected()` in `urls.py` works around this by setting `view_func.cls.authentication_classes` and `view_func.cls.permission_classes` directly.

16. **Admin endpoint test pattern:** Tests for `_protected()` endpoints must patch both `JanuaJWTAuthentication.authenticate` (returns `(admin_user, "fake-token")`) and `IsTezcaAdmin.has_permission` (returns `True`). Patching `CombinedAuthentication.authenticate` has no effect on admin endpoints. See `_start_admin_patches()` in `tests/api/test_admin_views.py` for the canonical pattern.

17. **`APIKey.rate_limit_per_hour` is capped:** Custom per-key rate limit overrides are capped at 100,000/hour in `TieredRateThrottle._get_limits()`. Model validators enforce 1–100,000 range.

18. **`.doc` extraction deps:** `retry_failed_non_leg` and the pipeline `.doc` extraction require either `antiword` or `libreoffice` on the system for legacy `.doc` files. `.docx` uses `python-docx` from `poetry install -E export`.

---

## CI/CD

- Python CI runs `poetry run black --check` and `poetry run pytest` (matrix: Python 3.11 + 3.12)
- Node CI runs `npm run lint:all` and `npm run build:all` (matrix: Node 20 + 22)
- E2E tests run against `docker-compose.e2e.yml` stack (blocking gate, Playwright with 2 CI retries)
- Security audits are blocking: `pip-audit` (runs inside Poetry venv) and `npm audit --audit-level=high` (Node)
- CodeQL/SAST runs on push/PR to main and weekly (Monday 6am UTC) for Python + JavaScript/TypeScript
- MCP server tests run in CI via `uv sync && uv run pytest`
- MCP server publishes to PyPI on `mcp-v*` tags via OIDC trusted publisher
- Deploy workflows push digest commits that can race with subsequent pushes -- use `git pull --rebase` before pushing
- `deploy-web.yml` / `deploy-admin.yml` do NOT trigger on the root `package-lock.json`. A fix that only changes the root lockfile merges without shipping; dispatch both workflows by hand (`deploy_ack=production`, `reason` >= 12 chars). `deploy-api.yml` does trigger on `pyproject.toml` / `poetry.lock`. Command and rationale: `SECURITY.md` → "Security baseline"
- Dependency security floors (next 16.4.5, axios 1.20.0, PyJWT 2.15.1, urllib3 2.8.0, WeasyPrint 70.0, plus the MCP server `uv.lock` floors) are pinned by `tests/test_dependency_floors.py`; raise a floor with the bump, never lower it
- R2 storage tests use `pytest.mark.skipif(not _has_boto3)` -- they skip in CI where boto3 is not installed
- WeasyPrint and the other optional deps are not installed in CI. The PDF export success path is tested with WeasyPrint replaced (`tests/api/test_export_pdf_render.py`). Real rendering is a manual check (`docs/guides/TESTING_STRATEGY.md`). The full skip inventory and the one known flaky test are in the same doc
- MCP server `/health` is registered with `@mcp.custom_route("/health", methods=["GET"])` in `packages/mcp-server/main.py`. Starlette 1.0 removed `@app.route`. `tests/test_app.py` imports `main` so an import-time break fails CI. `/mcp` answers 421 to any `Host` other than `127.0.0.1`/`localhost`/`[::1]` (FastMCP DNS-rebinding protection; see `packages/mcp-server/README.md`). The MCP Dockerfile installs from `uv.lock` with `uv sync --locked`
- `poetry.lock` must not resolve to a yanked release: `tests/test_dependency_floors.py` (`YANKED`) refuses pypdfium2 5.12.0
- Docker Compose services have resource limits (cpu/memory) to prevent runaway containers

### Quality gates (PR-blocking)

These gates run as discrete CI steps and fail the merge on regression:

| Gate | Threshold | Source |
|---|---|---|
| Backend coverage | `--cov-fail-under=60` (actual ~64%) | `.github/workflows/ci.yml` |
| Frontend coverage (`all: true`) | stmts 61 / branches 54 / funcs 58 / lines 62 (floor−2pp; actuals ~63/57/60/64) | `apps/web/vitest.config.mts` |
| Silent bare-except | 0 findings | `scripts/utils/audit_silent_excepts.py` |
| File size | 0 files >800 LOC outside allowlist | `scripts/utils/audit_file_sizes.py` |
| pip-audit | 0 high-severity CVEs in locked deps | CI step |
| npm audit | 0 high-severity CVEs (`--audit-level=high`) | CI step |
| CodeQL | 0 new alerts on PR | weekly + on-push |

Backend coverage gate has been ratcheted 44 → 48 → 51 → 54 → 56 → 60 across PRs #56, #77–80, and the WS-R1 push (PR #82). WS-R1 is now done; next ratchet is gated on WS-R5/R6 maturing per `docs/strategy/A_PLUS_PROGRESS_2026-04-27.md`.

## Commercial pipeline state (2026-11-26)

What is true for Tezca at each stage of the business pipeline on 2026-11-26.
The cross-repo source is the audit record in the private `internal-devops`
repository:
[`audits/2026-11-26-business-pipeline/README.md`](https://github.com/madfam-org/internal-devops/blob/main/audits/2026-11-26-business-pipeline/README.md)
(private; not readable from this public repository).

- **Discovery.** `tezca.mx` answers 200, but its edge answers AI crawlers 403,
  `llms.txt` included. The live sitemap lists 52 static, category and state
  URLs and no law pages, because the build-time law read in
  `apps/web/app/sitemap.ts` fails silently ([README → Features](README.md#features),
  [`apps/web/README.md`](apps/web/README.md)). *Update 2026-11-27:* the
  sitemap now renders per request and reads the law list in-cluster (Key
  Files → `apps/web/lib/sitemap-laws.ts`). The code
  counts no visits.
- **Prospecting.** Interest and newsletter events go to the CRM through
  `apps/api/crm_sync.py`, which no-ops while its webhook URL is unset.
- **Conversion and sales.** Tier names and prices come from Dhanam's catalogue
  (`apps/web/lib/dhanam-catalog.ts`); essentials, academic and institutional
  are for sale, `pro` and `pro_plus` are not («Monetization» above). Self-serve
  payment is not enabled: the upgrade link opens the booking page (still so on
  2027-01-02: Dhanam answers `not_sellable` for Tezca's plans). No trial is
  offered at checkout ([ROADMAP → What's Complete](ROADMAP.md#whats-complete-beyond-roadmap-documentation)).
- **Fulfillment.** A purchase does not reach Tezca today. Dhanam's production
  configuration registers no purchase webhook for Tezca, so
  `POST /api/v1/billing/webhook/` («Billing» above) receives nothing, and no
  service publishes to the `madfam:billing-events` stream that
  `apps/api/billing_stream_consumer.py` reads («Billing UI» above). Signed-in
  users are gated on the `tezca_tier` token claim. *Update 2027-01-02:* Tezca's
  side is ready. Left: open Tezca in Dhanam's checkout, name Tezca's webhook
  there, and put the shared secret in `tezca-secrets`
  ([`docs/guides/BILLING_EVENTS.md`](docs/guides/BILLING_EVENTS.md) →
  «Turning it on»).
- **Customer success.** `tezca.mx` has no mail (MX) record, so no `@tezca.mx`
  address receives mail. Use support@madfam.io for support; `/cuenta/billing`
  (`apps/web/app/cuenta/billing/page.tsx`) shows support@madfam.io. The
  two outbound letter drafts under `docs/strategy/partnerships/` now give
  hola@madfam.io. The PMF widget is off («Monetization» above).

## Strategy Documentation

`docs/strategy/` is the authoritative home for product/architectural strategy. Read these before assuming a feature priority. Index: [`docs/strategy/INDEX.md`](docs/strategy/INDEX.md).

| Doc | Purpose |
|---|---|
| `STRATEGIC_OVERVIEW.md` | High-level product vision (legacy, refresh pending) |
| `PRD.md` | Product requirements (legacy, refresh pending) |
| `COMPETITIVE_BENCHMARK_2026-04-27.md` | Tezca vs Buho/vLex/Tirant/Lexius/Help-AI gap analysis |
| `FEATURE_PARITY_PLAN_2026-04-27.md` | Gap-by-gap implementation plan, ecosystem-anchored. Source-of-truth for which tracks are in flight |
| `KARAFIEL_INTEGRATION_AUDIT_2026-04-27.md` | Tezca-side readiness for Karafiel as anchor paying customer; P0 SQL queries for operator |
| `SELVA_ONBOARDING_TICKET_2026-04-27.md` | Operator-side spec for provisioning the Selva relay client (unblocks `CHAT_BACKEND=selva`) |
| `CNPG_MIGRATION_PREP_2026-04-27.md` | Tezca-side connection-pool prep + cutover runbook (gated on RFC 0012 cluster) |
| `DOCKET_WATCHER_BOOTSTRAP_2026-04-27.md` | Bootstrap kit for the `madfam-org/docket-watcher` sibling repo (Q1-2027) |
| `A_PLUS_REMEDIATION_PLAN_2026-04-27.md` | Original 8-workstream A+ plan + rubric (still authoritative on dimensions) |
| `A_PLUS_PROGRESS_2026-04-27.md` | **Live A+ progress + forward plan.** Tracks PRs #55–80 (44%→61% backend coverage, 0 silent excepts, TLS pinning architecture). 6 remaining workstreams (WS-R1…WS-R6) with sequencing |
| `partnerships/` | Partner-specific integration agreements |

**Tracks shipped 2026-04-27 (PRs #46–52):** RMF scraper, `/preguntar` chat scaffold, state scrapers Wave 1A (4 states), `/cuenta/billing` scaffold, Karafiel audit doc, CNPG settings prep, docket-watcher spec, Selva onboarding ticket spec.

**A+ remediation shipped (PRs #55, #56, #75–83):** backend coverage 44%→**64%** (gate 60), frontend coverage 56%→**63%** with `all:true` (gates 61/54/58/62), 0 silent bare-except, 0 files >800 LOC, TLS fingerprint pinning architecture, silent-except CI gate, file-size CI gate, CVE SLO + Dependabot, scraper first-run checklist. **Composite grade: B+/B → A.** WS-R1 + WS-R2 ✅ DONE; remaining work (R3–R6: TLS capture, ISO 27001, synthetic monitoring, HA, Grafana) is operator/platform-side. See `A_PLUS_PROGRESS_2026-04-27.md`.

## Known Issues

The original 2026-04-23 ecosystem audit lives in the operator's private workspace, not in this repo. The H-numbers below refer to it.

Open (the one pending-work list for this repo, reviewed 2026-10-02; remove a
row in the PR that finishes it; **Kind** is *engineering* or *owner decision*):

| Item | Why it matters | Priority | Kind | Link |
|---|---|---|---|---|
| First-paid-customer blockers: Selva onboarding (`CHAT_BACKEND` flip), Stripe live keys and Tezca price IDs in Dhanam (`MONETIZATION_ENABLED` flip), Karafiel's Wave 1 Month 1 deliverables | Nothing can be sold until they land; the specs are in the repo | P1 | owner decision | [Selva onboarding ticket](docs/strategy/SELVA_ONBOARDING_TICKET_2026-04-27.md), [Karafiel integration audit](docs/strategy/KARAFIEL_INTEGRATION_AUDIT_2026-04-27.md) |
| Configure the MCP server for its public hostname before deploying it: pass `transport_security` with that host to `FastMCP(...)`, or rewrite `Host` at the proxy | `/mcp` answers **421** to any `Host` other than `127.0.0.1`/`localhost`/`[::1]` (FastMCP DNS-rebinding protection), so a deployment behind a public hostname fails every call. The server is published to PyPI and has no cluster deployment today | P2 | engineering | [`packages/mcp-server/README.md`](packages/mcp-server/README.md) |
| Pin `ghcr.io/astral-sh/uv` by version and digest in `packages/mcp-server/Dockerfile` | `uv:latest` is a mutable tag, so two builds of the same commit can use different `uv` binaries | P3 | engineering | — |
| Scraper TLS: capture fingerprints for the 10 hosts still on `INSECURE_HOSTS` (`scripts/utils/capture_tls_fingerprint.py <host>`) | Moves each host from the unverified fallback to a pinned leaf; the policy is in `SECURITY.md` | P2 | engineering (needs a stable network run) | [`SECURITY.md`](SECURITY.md#tls-verification-on-government-scrapers) |
| State coverage: 16 of 32 states have scrapers; Wave 1B (8 states) and Wave 1C (8 hostile portals) remain | Needed before any full-parity claim | P2 | engineering | [ROADMAP → Wave 1B](ROADMAP.md#next-sprint-wave-1b--state-coverage-1632--2432) |
| Elasticsearch is single-node | A node failure is a full search outage (search degrades to empty results) | P2 | engineering | [ROADMAP → Codebase Audit](ROADMAP.md#codebase-audit-2026-03-20) |
| Re-triage the 22 gaps in the 2026-03-20 codebase audit into this list | Several have landed since (for example backend coverage is gated at 60%, not 44%); the audit table is a dated snapshot | P3 | engineering | [ROADMAP → Codebase Audit](ROADMAP.md#codebase-audit-2026-03-20) |

Resolved:
- ~~**🟠 H2: CORS echoes `*` when `Origin` header missing on API-key preflight**~~ — Fixed 2026-04-23 (#37, #40): missing Origin now 403s, allowed Origins echo back with `Vary: Origin`.
- ~~**🟡 M3: `DEBUG=True` in `.env`**~~ — Resolved 2026-04-27: `.env` is not tracked and not present in repo; `.env.example` ships `DEBUG=False`. No prod workload risk from this vector.
- ~~**🟡 H13: `.env` committed**~~ — Resolved: `.gitignore` covers `.env`, `.env.local`, `.env.*.local`, `.env.production`. Verified absent from `git ls-files`.
- ~~**🟡 RMF scraper stub deleted with no replacement**~~ — Resolved 2026-04-27 (#46): full RMF scraper + ingest command + Celery beat schedule. SAT regulatory feed available for Karafiel's compliance use case.
- ~~**🟡 No first-party AI assistant**~~ — Resolved 2026-04-27 (#47, #49): `/api/v1/chat/preguntar/` scaffold ships behind `CHAT_ENABLED=false`. Selva onboarding ticket spec landed; flip is one env-var change once Selva provisions `tezca-selva-relay`.
- ~~**🟡 No subscription billing UI**~~ — Resolved 2026-04-27 (#51): `/cuenta/billing` scaffold ships behind `MONETIZATION_ENABLED=false`. Tezca delegates to Dhanam — zero Stripe keys held.

<!-- END LEGACY_CLAUDE_IMPORT -->
