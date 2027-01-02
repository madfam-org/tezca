# Authentication — Janua Integration

Tezca authenticates users through Janua, a self-hosted OIDC provider in the MADFAM ecosystem. This is the most complete Janua integration across MADFAM projects and serves as the reference implementation for other repos.

---

## Architecture

```
Browser
  |
  |  1. OAuth authorize redirect
  v
Janua (OIDC Provider)
  |
  |  2. Authorization code + client secret exchange
  v
Next.js App (SSR)                      Admin App
  |  @janua/nextjs-sdk                   |  Same auth pattern,
  |  (server-side session management)    |  separate client config
  |                                      |
  |  3. API requests with Bearer token   |
  v                                      v
Backend API (JWT validation)
```

Tezca uses `@janua/nextjs-sdk` for server-side authentication in the Next.js App Router. The SDK handles the full OAuth flow, session management, and token refresh on the server side. The backend API independently validates JWTs for all API requests.

The admin app uses the same authentication pattern with a separate OAuth client configuration.

---

## Environment Variables

| Variable | Description |
|----------|-------------|
| `JANUA_CLIENT_ID` | OAuth client ID for the Tezca application, registered in Janua. |
| `JANUA_CLIENT_SECRET` | OAuth client secret. Tezca uses a confidential client, so this value is required and must be kept secret. |
| `JANUA_ISSUER_URL` | The Janua API base URL. Production: `https://api.janua.dev`. |
| `JANUA_AUDIENCE` | The expected audience claim: `tezca-api`. |

These variables must be set in the server environment (`.env.local` for development, deployment secrets for production). Do not expose `JANUA_CLIENT_SECRET` to the browser.

---

## OAuth Client Registration

Register an OAuth client in the Janua dashboard with the following settings:

| Field | Value |
|-------|-------|
| Application Name | Tezca |
| Client Type | Confidential |
| Audience | `tezca-api` |
| Redirect URI | `https://tezca.dev/api/auth/callback/janua` |
| Grant Type | Authorization Code |

For the admin app, register a separate OAuth client with its own client ID, secret, and redirect URI.

---

## Audience Validation

Every JWT issued by Janua contains an `aud` (audience) claim. Tezca's backend rejects tokens where the `aud` claim does not match `tezca-api`.

This prevents cross-application token reuse. A token issued for a different MADFAM service (e.g., `stratum-tcg-api` or `yantra4d-api`) cannot be used to access Tezca's API, even though all tokens are signed by the same Janua instance.

The audience value must be consistent across:

1. The `JANUA_AUDIENCE` environment variable in Tezca.
2. The audience field in the Janua OAuth client registration.
3. The audience parameter included in the authorization request by the SDK.

---

## Tier-Based Authorization

After authentication, every request gets a tier that controls feature access and rate limits. Tiers are managed by Dhanam (billing) and embedded as JWT claims by Janua.

### Tier Hierarchy

| Tier | Rank | Audience | Description |
|------|------|----------|-------------|
| `anon` | 0 | Unauthenticated | Most restrictive limits. TXT export only. |
| `community` | 1 | Self-hosters | Free. Generous resource access (1K search/page, bulk download, API keys). |
| `essentials` | 2 | Individual researchers | Entry paid. PDF/JSON export, 50 results/page. |
| `academic` | 3 | Academic institutions | Mid paid. LaTeX export, search analytics, bulk download. |
| `institutional` | 4 | Government/enterprise | Top paid. DOCX/EPUB export, webhooks, graph API. |
| `madfam` | 5 | Internal MADFAM | All features enabled, highest limits. |

Legacy tier names are normalized automatically: `free` → `essentials`, `pro`/`premium`/`enterprise` → `academic`, `internal` → `madfam`.

### JWT Claim Extraction

`CombinedAuthentication` (API) and `AuthContext` (web, via `apps/web/lib/tezca-tier.ts`) read a Janua user's tier ONLY from Tezca's own entitlement, in this order:

1. `tezca_tier` -- the `{product}_tier` claim Janua mints from a Tezca catalog purchase (org `product_tiers` or a per-user grant), and `madfam` for MADFAM operator clients.
2. A `tezca:<tier>` entry in `madfam_entitled_products`, when `tezca_tier` is absent.
3. Otherwise `free_member` (the catalog's `free` tier for a signed-in user).

The generic `tier` and `plan` claims are **never** read. They summarize whatever product the user's organization pays for, so reading them would give a buyer of another MADFAM product paid Tezca features. Janua's own default `tier` is `community`, which is also the name of a Tezca tier; it is not a Tezca entitlement.

Claim values map as follows; anything else (another product's tier name, a typo, a non-string) fails closed to `free_member`, and a present but unusable `tezca_tier` is never overridden by the fallback:

| Claim value | Tezca tier |
|-------------|------------|
| `free`, `free_member` | `free_member` |
| `community` | `community` |
| `essentials` | `essentials` |
| `academic` | `academic` |
| `institutional` | `institutional` |
| `pro`, `pro_plus`, `premium`, `enterprise` (legacy/unsellable) | `academic` |
| `madfam`, `internal` | `madfam` |

The product-specific `tezca_tier` claim allows a user to have different tiers across MADFAM products (e.g., `academic` on Tezca but `essentials` on Yantra4D).

In self-hosted mode (`TEZCA_DEPLOYMENT=self-hosted`), the effective tier is capped at `academic` via `get_effective_tier()`.

### Feature Gating

Use `RequireTier` for monotonic rank-based gating and `RequireFeature` for feature-flag-based gating (supports non-monotonic features like bulk_download):

```python
from apps.api.middleware.tier_permissions import RequireTier, RequireFeature

# Rank-based: academic (rank 3) and above
@permission_classes([RequireTier.of("academic")])
def analytics_endpoint(request):
    ...

# Feature-based: only tiers with bulk_download=true in tiers.json
@permission_classes([RequireFeature.of("bulk_download")])
def bulk_endpoint(request):
    ...
```

For individual feature flags, use `check_feature()`:

```python
from apps.api.middleware.tier_permissions import check_feature

if check_feature(request.user.tier, "search_analytics"):
    ...
```

Feature definitions and per-tier limits are in `apps/api/tiers.json`.

### Rate Limiting by Tier

Tier limits from `tiers.json` control request quotas:

| Tier | API requests/day | Search results/query |
|------|-----------------|---------------------|
| `essentials` | 500 | 25 |
| `pro` | Unlimited (-1) | Unlimited (-1) |
| `madfam` | Unlimited (-1) | Unlimited (-1) |

Use `get_tier_limits(tier)` to retrieve the full limits dict for rate limiter configuration.

---

## Web App

Signing in happens on Janua's own page, with the authorization code flow and PKCE. That is what gives a token for `tezca-api`. Janua's password endpoint (`/api/v1/auth/login`, which `<SignIn>` of `@janua/nextjs` uses) gives one for another audience, and Tezca's API refuses it.

| Step | Where |
|------|-------|
| The button goes to `/api/auth/sso`, which sends the browser to Janua | `app/api/auth/sso/route.ts` |
| Janua returns to `/api/auth/callback`, the address registered for the client. The server exchanges the code and keeps the refresh token in an `HttpOnly` cookie | `app/api/auth/callback/route.ts` |
| `/auth/callback` gets the access token and goes on to where the person was going | `app/auth/callback/page.tsx` |
| The page asks `/api/auth/token` for a new access token before the old one expires. Janua reads the person's plan again each time | `app/api/auth/token/route.ts`, `lib/session.ts` |
| Signing out ends the session here and in Janua | `app/api/auth/[...janua]/route.ts` |

- `/api/auth/token` answers 401 when the session is over and 503 when Janua did not say. Only 401 signs the person out.
- A reader who is not signed in causes no request to any of these addresses.
- The server needs `NEXT_PUBLIC_JANUA_PUBLISHABLE_KEY` (the client id) and `JANUA_SECRET_KEY` (that client's secret).
- New accounts are made with Janua's sign-up form on `/login`, because Janua's page has no link to make one. The person then signs in like everyone else.

---

## Admin App

The admin interface uses the same Janua authentication mechanism but with a separate OAuth client configuration. This separation allows:

- Different redirect URIs for the admin domain.
- Independent client secret rotation without affecting the main application.
- Distinct access control policies if needed.

The admin app's environment variables follow the same naming convention (`JANUA_CLIENT_ID`, `JANUA_CLIENT_SECRET`, etc.) but are set to the admin-specific OAuth client values.

### skipRemoteAuth Mode

The admin app sets `skipRemoteAuth: true` in the Janua SDK configuration. This flag prevents the SDK from making direct browser-side API calls to `auth.madfam.io`, which would be CORS-blocked since Janua only allows server-side requests.

When `skipRemoteAuth` is enabled:

- The SDK derives user information from the JWT token stored in `localStorage` (base64-decoded payload) instead of calling `getCurrentUser()` on the remote API.
- The 60-second auth state polling interval is disabled (no remote auth checks).
- Token refresh and OAuth callback handling continue to work normally.

This flag is appropriate for apps that manage authentication server-side (e.g., via httpOnly cookies and a `/api/auth/me` proxy route). The admin app uses `AdminAuthBridge` to hydrate the SDK's localStorage from server-side session tokens, so the remote API call is unnecessary.

```typescript
const januaConfig = {
    baseURL: "https://auth.madfam.io",
    apiKey: process.env.NEXT_PUBLIC_JANUA_PUBLISHABLE_KEY,
    autoRefreshTokens: true,
    skipRemoteAuth: true, // Prevent CORS-blocked getCurrentUser() calls
};
```

`autoRefreshTokens: true` applies in the browser only. Both apps render the
provider through a wrapper (`apps/admin/lib/auth.tsx`, `apps/web/lib/janua.tsx`)
that builds the server-side client with `autoRefreshTokens: false`: the Janua
SDK 0.1.x starts a never-cleared refresh interval per client, and the provider
builds a client on every server render, which leaked memory until the pod was
OOM-killed. See `docs/deployment/PRODUCTION_DEPLOYMENT.md` Gotcha 14.

### SSO Domain Enforcement

The admin sign-in page detects email domains that require SSO and prevents the email/password form from submitting for those domains. This avoids a 502 error that occurs when the server-side login proxy hits Cloudflare's HTML challenge page instead of Janua's JSON API.

**Enforced domains**: `madfam.io`

When a user types an email with an SSO-enforced domain:

1. The password field is replaced with an "Cuenta de organización — usar SSO" hint.
2. The submit button changes to "Continuar con SSO".
3. Submitting the form redirects to `/api/auth/sso` (the PKCE OAuth flow) instead of calling the login proxy.

To add a new SSO-enforced domain, update the `SSO_DOMAINS` array in `apps/admin/app/sign-in/page.tsx`.

### Email/Password Login Proxy

The admin app includes a server-side proxy route at `/api/auth/login` that forwards email/password credentials to Janua's `/api/v1/auth/login` endpoint. This avoids CORS issues since browser-to-Janua requests are blocked.

The proxy includes Content-Type validation: if Janua returns HTML (e.g., a Cloudflare challenge page) instead of JSON, the proxy returns a 503 with a user-friendly message directing the user to SSO.

---

## Reference Implementation

Tezca is the most complete Janua integration in the MADFAM ecosystem. When implementing Janua auth in a new project, use this repo as a reference for:

- **Next.js SSR auth flow**: Server-side token exchange and session management with `@janua/nextjs-sdk`.
- **Confidential client pattern**: Secure client secret handling on the server, never exposed to the browser.
- **Audience isolation**: Per-application audience claims preventing cross-app token reuse.
- **Admin separation**: Independent auth configuration for admin interfaces.

Other MADFAM repos with Janua integrations (for comparison):

| Repo | Stack | Auth Pattern |
|------|-------|--------------|
| Stratum-TCG | FastAPI + React | JWKS validation, public client with PKCE |
| Yantra4D | Flask + Vite | Middleware decorators, role/tier enforcement |
| Tezca | Next.js | SSR confidential client (this repo) |

---

## Troubleshooting

### 401 Unauthorized on API requests

**Possible causes**:

- **Audience mismatch**: The token's `aud` claim does not match `tezca-api`. Verify the OAuth client registration in Janua.
- **Expired token**: The access token has expired and the SDK failed to refresh it. Check server logs for refresh errors.
- **Missing Authorization header**: The request did not include a Bearer token. Verify the SDK is attaching tokens to API requests.

### OAuth callback errors

**Symptom**: Redirect to `/api/auth/callback/janua` fails with an error page.

**Possible causes**:

- **Redirect URI mismatch**: The callback URL does not match what is registered in Janua. The value must be exact, including protocol, domain, and path.
- **Invalid client secret**: `JANUA_CLIENT_SECRET` is incorrect or has been rotated without updating the Tezca environment.
- **Janua unreachable**: The server cannot reach `JANUA_ISSUER_URL` to exchange the authorization code.

### Cross-app token reuse rejected

**Symptom**: A user authenticated in another MADFAM app receives a 401 when calling Tezca's API.

**Cause**: This is expected behavior. Audience validation ensures tokens are scoped to a single application. The user must authenticate through Tezca's own OAuth flow.

### Admin app authentication fails independently

**Symptom**: The main app works but the admin app returns auth errors.

**Cause**: The admin app uses a separate OAuth client. Check that the admin-specific `JANUA_CLIENT_ID` and `JANUA_CLIENT_SECRET` are set correctly in the admin app's environment.

### Session lost after deployment

**Symptom**: Users are logged out after a deployment.

**Cause**: Server-side sessions may be stored in memory or in a store that was cleared during deployment.

**Fix**: Verify the session store configuration. Use a persistent store (e.g., Redis) for production deployments to preserve sessions across restarts.

### 403 Forbidden on tier-gated endpoints

**Symptom**: Authenticated user gets a 403 with a message about upgrading their tier.

**Cause**: The user's tier (from JWT claims) does not meet the endpoint's minimum tier requirement. The response body includes an upgrade URL.

**Fix**: Verify the user's subscription status in Dhanam. Check that Janua is issuing the correct `tezca_tier` claim. If the user recently upgraded, they may need to re-authenticate to get a fresh token with the updated claim.
