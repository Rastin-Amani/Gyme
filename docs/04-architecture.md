# 04 — Architecture

**Verification status:** everything here is derived from reading the current
source (`app/**`, `frontend/**`, `pb_migrations/**`, `Dockerfile`). Where
behavior depends on the external PocketBase instance (deployed schema, API
rules), it is marked.

---

## 1. System context

Gyme is a server-rendered web application. There is no SPA, no REST/JSON API
for the UI, and no client-side data store: the FastAPI backend renders full
Jinja2 HTML pages and modal fragments, while small Svelte 5 islands hydrate
interactive widgets (`[data-island]` + localized `data-props`). All persistence
— records, authentication, file storage — is delegated to an external
**PocketBase** instance over HTTP using the official Python SDK.

```mermaid
flowchart LR
    U["Browser\n(PWA: Jinja2 SSR + Svelte 5 islands via Vite)"]
    F["FastAPI app\napp.main:app"]
    PB["PocketBase\n(external)"]

    U -- "Full-page form POSTs + fetch()\n(modal GET, DELETE)" --> F
    F -- "records / auth / files\n(pocketbase SDK)" --> PB
    PB -- "auth tokens, record files\n(logos, progress photos)" --> U
```

Component inventory:

| Layer | Location | Responsibility |
| --- | --- | --- |
| App assembly | `app/main.py` | Router registration, static mount, version, prod gating of docs/debug, `ALLOWED_HOSTS` trust |
| Middleware | `app/middleware.py` | Tenant resolution, authentication, access logs |
| Routers | `app/routes/**` (+ `app/routes/user/**`) | HTTP endpoints; form parsing; flash redirects / fetch responses |
| Services | `app/services/**` | All PocketBase queries/filters and business rules |
| Templates | `app/templates/**` | base/layout/page/form/modal/component hierarchy (LTR) |
| Template env | `app/templates.py` | Jinja2 environment, `_`/`ngettext`/`locale` globals + locale-aware date filters |
| PB clients | `app/pb.py` | `PB_URL` config, `get_pb()` factory |
| Logging | `app/logging_config.py` | structlog pipeline with request context |
| Static assets | `app/static/**` | Vite-built `app.css`/`app.js`, hashed island chunks, fonts, workbox chunks, swagger assets |

## 2. Request lifecycle

Every request passes through exactly one middleware, `TenantMiddleware`
(`BaseHTTPMiddleware`), registered globally:

```mermaid
sequenceDiagram
    participant B as Browser
    participant M as TenantMiddleware
    participant PB as PocketBase
    participant R as Route handler

    B->>M: HTTP request (Host header, pb_auth cookie?)
    M->>PB: tenants.get_first_list_item(domain="<host>")
    M->>M: request.state.tenant = tenant (or None)
    Note over M: bind req_id + tenant_id to logging context
    M->>PB: load pb_auth token, users.auth_refresh()
    alt valid token
        M->>M: request.state.user / role set
    else invalid/expired
        M->>M: clear auth store, treat as anonymous
    end
    alt path = "/" (any tenant)
        M-->>B: 303 → /dashboard if authenticated, else /login
    end
    alt anonymous and path not public
        M-->>B: 303 → /login
    end
    M->>R: dispatch
    R->>PB: queries via services layer
    R-->>B: HTML page / dialog partial / 303 or fetch response
    M-->>B: request.completed log (status, duration_ms)
```

Step-by-step behavior (all verifiable in `middleware.py`):

1. A short `req_id` (8-char UUID prefix) is generated and attached to
   `request.state` and to the structlog context along with `tenant_id`.
2. The hostname (Host header without port) is looked up in the `tenants`
   collection by exact `domain` match. No match ⇒ `request.state.tenant = None`.
3. If a `pb_auth` cookie exists, the token is loaded into the request's
   PocketBase client and validated via `pb.collection("users").auth_refresh()`.
   A successful verification is remembered for 30 s per process (see
   **Performance model**), so repeat requests in a session skip the call. On
   any error (expired, revoked, password changed) the client drops the cache
   entry and treats the request as anonymous. The resolved user and its `role`
   (default `"trainee"`) go onto `request.state`.
4. Redirect rules:
   - `/` → `303` to `/dashboard` if authenticated else `/login`, regardless of
     the tenant (`is_main` is no longer read).
   - Any non-public path while unauthenticated → `303 /login`. Public paths:
     `/login`, `/logout`, `/static/*`, `/manifest.json`, `/sw.js`,
     `/favicon.ico`, `/locale`. `/healthz` is served before these checks
     (PB-free liveness endpoint).
5. The request proceeds; start/end are logged as `request.started` /
   `request.completed` with method, path, role, status, duration. Exceptions
   are logged as `request.error` with traceback and re-raised.
6. Logging context is cleared at the end of the request.

**Consequence for operations:** every hostname served must exist in `tenants`.
Unknown hosts on private routes are redirected to `/login` (or to `/status` in
managed-cloud mode) before handlers run; on the public login page, submitting
credentials yields the inline "System error: Gym not found!" error (handled
explicitly in `routes/auth.py`). Dev-only `*.localhost` previews fall back to
the local tenant record.

## 3. Authentication & session model

- **Credential check** happens only in PocketBase
  (`users.auth_with_password`) inside `services/auth.login_user`. After a
  successful password check, the user's `tenant` field is compared against the
  host-derived tenant id; mismatch ⇒ immediate logout-clear and failure
  («Invalid tenant access» logged as `login_cross_tenant_denied`).
- **Session transport** is the PocketBase auth token in an `pb_auth` cookie:
  `HttpOnly`, `SameSite=Lax`, `Secure` set conditionally via
  `security.cookie_secure_flag()` (True when `ENV=production` or the request
  arrived over https/x-forwarded-proto). There are no server-side sessions;
  the token is re-validated against PocketBase at most once every 30 s per
  process (cached verification, `middleware.py`), so **revocation and password
  changes can take up to 30 s to take effect** on a warm process. Login is rate
  limited in-memory to 5 attempts per 5 minutes per IP+identity+tenant.
- **Account creation** (`services/auth.create_user`) generates a random
  15-character password (never set to the email), with `emailVisibility=True`,
  and returns it once so the create flow can show it in the success flash
  (15 s, `duration=15000`). It is not readable afterwards; a lost password is
  reset through PocketBase admin. The legacy error message still warns about
  duplicate/short emails (PocketBase enforces ≥8-char passwords).
- **Password change** (`POST /change-password`) validates confirmation +
  minimum length in the route, calls PocketBase's `oldPassword/password/
  passwordConfirm` update, then immediately re-authenticates with the new
  password and re-issues the cookie so the session survives.
- **Authorization** is coarse role-based routing, enforced in two places:
  - middleware: anonymous → `/login`;
  - routes: `user.role == "trainee"` redirects away from all owner/coach pages
    to `/user/dashboard`; non-trainees are redirected away from `/user/*` pages.
  - coach scoping happens in query construction: coaches see only trainees
    reachable through their own plans (`services/trainee.list_trainees`
    collects plan trainee ids for the current coach) and only their own plans
    (`routes/plan.py` forces `coach_id = user.id`).

There is no per-object ACL logic in the app beyond tenant scoping in query
filters; record-level security ultimately depends on PocketBase API rules
(defined in `pb_migrations/`, though a deployed instance can drift from them).
IDs are always combined with a `tenant="..."` filter in service queries.

## 4. Data model

All collections live in PocketBase. Field lists below match the checked-in
migrations in `pb_migrations/` and the payloads/filters in the code:

```mermaid
erDiagram
    tenants ||--o{ users : "domain-scoped accounts"
    tenants ||--o{ trainees : ""
    tenants ||--o{ plans : ""
    tenants ||--o{ progress_logs : ""
    users ||--o| trainees : "trainees.user"
    users ||--o{ plans : "plans.coach"
    trainees ||--o{ plans : "plans.trainee"
    trainees ||--o{ progress_logs : "progress_logs.trainee"
    plans ||--o{ training_items : "plan"
    plans ||--o{ diet_items : "plan"
    plans ||--o{ steroid_items : "plan"
    plans ||--o| plan_progress : "current day pointer"
```

| Collection | Fields used by the code | Notes |
| --- | --- | --- |
| `tenants` | `domain`, `name`, `logo` (file), `theme`, `brand_theme` (map rendered as CSS vars), `brand_colors` (`base_100`, `base_content`), `primary_color`, `is_main`, managed-cloud `status`, `plan_id`, `billing_interval`, `subscription_id`, `signup_id`, `cloud_account_id` | one record per served hostname; `is_main` is no longer read by the app (the marketing site is a separate application); cloud fields are only enforced when `MANAGED_CLOUD` is on |
| `users` (auth) | `email`, `password`, `first_name`, `last_name`, `phone`, `tenant`, `role` (`owner`/`coach`/`trainee`), `emailVisibility` | coaches *and* owners are plain users with roles; there is also a separate `coaches` reference in one query (see known issues) |
| `trainees` | `tenant`, `user`, `status` (`active`/`inactive`, default `active` on create), `gender`, `birthdate`, `blood_type`, `height`, `weight`, `training_history`, `steroid_history`, `supplement_history`, `limitations`, `notes` | list views expand `user` |
| `plans` | `tenant`, `type` (`training`/`diet`/`steroid`), `trainee`, `coach`, `start_date`, `end_date`, `days_per_week`, `status` (`active`/`inactive`; `draft` is counted by dashboard stats but not offered in the form), `notes`, `is_template` (bool), `template_name` | templates = rows with `is_template=true`; list views expand `trainee,coach,trainee.user` |
| `training_items` | `tenant`, `plan`, `name`, `category`, `seq` (day), `order`, `sets`, `reps`, `weight`, `rest_seconds`, `notes` | category persisted by item create/update and used for trainee grouping |
| `diet_items` | `tenant`, `plan`, `meal_name`, `name` (food), `quantity`, `seq`, `order`, `notes` | |
| `steroid_items` | `tenant`, `plan`, `name`, `type` (`supplement`/`steroid`), `dosage`, `frequency`, `seq`, `order`, `notes` | |
| `progress_logs` | `tenant`, `trainee`, `height`, `weight`, `chest`, `waist`, `hip`, `arms`, `bmi`, `bfp`, `bmr`, `tdee`, `lbm`, `whr`, `notes`, `progress_photos` (files ≤5) | metrics computed client-side |
| `plan_progress` | `tenant`, `plan`, `current_seq` | one row per started plan; "Done" advances/wraps `current_seq` |
| `leads` | `name`, `phone`, `position`, `coaches_count`, `trainees_count`, `gym_name`, `note` | written by the separate marketing site; this app no longer writes leads |

### Trainee "today" computation

The trainee dashboard (`routes/user/dashboard.py`) does not paginate by date;
it works on a per-plan **day pointer**:

1. Load the trainee's plans (`get_plans_by_trainee`), split by type into
   `training` / `diet` / `steroid` buckets.
2. For each plan, fetch its single `plan_progress` row (or assume seq 1).
3. Fetch items where `seq == current_seq` (`get_items_by_plan_seq`), sorted by
   `seq`,`order`.
4. Render those items grouped by `meal_name` (diet) or `category` (training).
5. `POST /user/plans/{id}/done` recomputes the sorted distinct `seq` list,
   advances to the next entry with wrap-around, updates/creates the
   `plan_progress` row, and redirects back to `/user/dashboard` with a flash
   toast.

## 5. Server ↔ browser interaction contract

Pages are plain full-page navigations; the Svelte/TS client runtime
(`frontend/src/main.ts`) adds gentle progressive enhancement:

| Mechanism | Emitted by | Effect |
| --- | --- | --- |
| Flash cookie `gyme_flash` | `utils.flash_redirect()` / `delete_response()` after mutations | Middleware reads it into `request.state.flash`; base.html passes it to the Svelte `ToastHost` island (auto-dismiss ~4.8 s) |
| `303` redirects | form POST handlers | Browser follows and shows the flash toast on the next page |
| `200` + `X-Gyme-Redirect` | `utils.delete_response()` on `DELETE` fetches | `main.ts` navigates to the redirect target; flash cookie survives until then |
| `X-Requested-With: XMLHttpRequest` modal GET | `[data-modal-open]` buttons | Fetches server-rendered modal partial into `<dialog>` (`layouts/modal.html`) |
| Svelte islands (`[data-island]` + `data-props` JSON) | templates for rich fields/toasts/log forms | Hydrate in `frontend/src/islands.ts`; props carry localized strings |
| `<details>` filter panels / `[data-tabs]` | list pages / trainee dashboard | Native open state + `main.ts` tab switching; no server fragment swaps |

## 6. Templates

```
base.html                     lang/dir from locale, theme vars, offline banner,
│                             flash toast host fallback, SW registration,
│                             iOS splash generator, locale switcher in header
├── layouts/dashboard.html    back button, tenant name/logo header, bottom dock
│   ├── pages/owner/…         dashboard, trainees(+detail), coaches(+detail),
│   │                         plans(+detail), profile
│   ├── pages/user/…          today dashboard, plans(+detail), profile
│   └── pages/auth/change_password.html
├── pages/auth/login.html     login card + iOS install overlay
├── forms/*.html              full-page create/edit forms (trainees, coaches,
│                             plans, progress_logs)
├── modals/*.html             server-rendered `<dialog>` partials loaded on demand
│                             (items_form, apply_template, confirm_delete, progress_log_edit)
└── components/*.html         reusable fragments (dashboard_stats, coach_stats,
                              dashboard_content, locale_switcher, phone_field, datepicker)
```

Jinja2 globals/filters: `app_version` global; `_` and `ngettext` from gettext
(exposed globally) plus a `locale` proxy; date filters (`loc_date` / `loc_year`,
aliased as `jalali_date` / `jalali_year` for backwards compatibility) convert
PocketBase datetime strings (`YYYY-MM-DD[ HH:MM:SS(.f)]`, optional trailing
`Z`) to the Gregorian calendar — a Babel medium date / year for the active
locale, falling back to `%Y-%m-%d`. On bad input they return the raw string
with a `date_parse_error` warning.

Theme resolution (`base.html`): Paper & Pine tokens live in
`frontend/src/app.css` with `prefers-color-scheme` dark mode (no `data-theme`
attribute); custom tenants inject a `:root { --var: value }` block from the
`brand_theme` map when `tenant.theme == 'custom'`.

## 7. Frontend build pipeline

- Source lives in `frontend/`: `src/main.ts` (runtime: modals, tabs, DELETE
  fetch, submit loading, count-up, reveal), `src/islands.ts` (Svelte 5 islands:
  ToastHost, PhoneField, DateField, PasswordField, ProgressLogForm),
  `src/app.css` (Tailwind 4 + Paper & Pine tokens + `.app-*` CSS),
  `src/lib/components/ui/**` (shadcn-svelte primitives).
- Vite (`frontend/vite.config.ts`) builds to `frontend/dist`; `scripts/copy-build.mjs`
  publishes `app.js`, `app.css`, and hashed `assets/*` chunks to `app/static/`
  with `.br`/`.gz` siblings and clears stale hashed JS/CSS while keeping fonts
  and licenses.
- Committed built artifacts mean the Python app runs without Node; Node is only
  needed to regenerate assets after template/frontend changes
  (`npm --prefix frontend install`; `npm run build`).

## 8. PWA internals

- `GET /manifest.json` (`routes/pwa.py`) builds a manifest per request from the
  tenant record: name/short_name = gym name; icons = tenant logo rendered
  through PocketBase thumb generator (`?thumb=192x192f` / `512x512f`) or
  fallback static icons; standalone portrait, dark background `#1d232a`,
  `start_url=/login`.
- `GET /favicon.ico` redirects to a 32×32 thumb of the tenant logo or the
  bundled favicon.
- `GET /sw.js` serves `app/static/sw.js` with `__CACHE_VERSION__` replaced by
  `ASSET_VERSION` (cache names embed the version, so deploying purges old
  caches); served with `Service-Worker-Allowed: /` and `Cache-Control:
  no-cache`.
- Service worker strategies (Workbox modules self-hosted under
  `/static/js/`):
  - same-origin css/js/font/json: StaleWhileRevalidate, max 60 entries /
    30 days;
  - same-origin images: cache-first, add to image cache on success.
    Cross-origin images (PocketBase photos/logo) bypass the worker — proxying
    them broke thumbnails under the page CSP, so the browser loads them
    directly;
  - navigations/HTML: network-first; on failure fall back to cached copy of
    that URL, then cached `/offline/`, then an inline offline response
    (503).
- `base.html` shows/hides the offline banner from `navigator.onLine` events;
  navigation is full-page, so the banner is rendered fresh on each load.
- iOS specifics: first-visit "Add to Home Screen" overlay (dismissal persisted
  in `localStorage`), and a canvas-generated `apple-touch-startup-image` built
  from the tenant logo/colors/name.

## 9. Logging & observability

- structlog configured once in `logging_config.py`: ISO UTC timestamps,
  log level + logger name, `req_id` and `tenant_id` merged from contextvars,
  pretty console renderer when `ENV=dev`, JSON renderer otherwise.
- uvicorn's access log is silenced (middleware emits richer lifecycle events);
  `httpx`/`httpcore` debug noise is clamped to WARNING.
- Event vocabulary examples: `login_success`, `login_cross_tenant_denied`,
  `auth_refresh_failed`, `request.started/completed/error`,
  `plan.list_pagination`, `template.apply_failed`,
  `progress_log.create_failed`, `item.delete_failed`.

If structlog import fails, `main.py` degrades to stdlib logging with a warning.

## 10. Configuration surface

Environment variables (see [06-configuration-deployment.md](06-configuration-deployment.md)):
`PB_URL`, `ENV`, `ALLOWED_HOSTS` (optional; enables FastAPI's
`TrustedHostMiddleware`), and the managed-cloud pair `MANAGED_CLOUD` /
`CLOUD_PORTAL_URL`. Feature gating done with them:

| Concern | dev (default) | production |
| --- | --- | --- |
| Swagger `/docs` + `/openapi.json` | available | removed (`docs_url=None` always; custom docs + schema gated on `IS_PROD`) |
| `/debug/*` routes | registered | router excluded AND its routes cleared defensively |
| Log rendering | console (pretty) | JSON |
| Template auto-reload | enabled | disabled |
| Managed cloud | only if `MANAGED_CLOUD` set | only if `MANAGED_CLOUD` set |

## 11. Known structural quirks (summary)

Full analysis in [07-troubleshooting-known-issues.md](07-troubleshooting-known-issues.md);
architecture-relevant ones:

- Mixed PocketBase client usage: middleware and most routes use a per-request
  client from `get_pb()`, but `services/auth.py`, `services/tenants.py` share
  module-level singletons whose `auth_store` mutates during login — acceptable
  today because those paths don't rely on stored state afterwards, but it is a
  latent concurrency hazard.
- Template date filters (`loc_date` / `loc_year`, aliased `jalali_date` /
  `jalali_year`) render Gregorian dates in `templates.py` for every locale (see
  [02-getting-started.md](02-getting-started.md) i18n note).
- Coaches are `users` records with `role="coach"`; there is no separate
  `coaches` collection.
- Managed-cloud status gating and plan limits are off unless `MANAGED_CLOUD`
  is enabled, so self-hosted installs ignore tenant `status`/`plan_id`.

## 12. Performance model

Everything below is on the request path and on by default; each item is
verifiable where it is named.

- **One connection pool.** `get_pb()` (`app/pb.py`) shallow-copies one
  process-wide PocketBase blueprint, giving every request its own `auth_store`
  and record services while sharing the httpx connection pool. PocketBase calls
  cost a request, not a TLS handshake.
- **Cached token verification.** A successful `auth_refresh()` is remembered
  for 30 s (`_AUTH_TTL` in `middleware.py`), bounded to 1024 entries per
  process. This is the only place where auth is not re-checked per request, so
  it bounds how long a revoked token can still be used: 30 s. Multi-instance
  deploys cache independently.
- **Parallel independent reads.** `pmap()` (`app/utils.py`) runs independent
  PocketBase queries through a shared bounded thread pool (8 workers) and
  preserves input order. Dashboard aggregates, plan/trainee detail reads and
  the trainee Today view use it (or the dashboard bundle's single query wave),
  so page latency is the slowest query instead of the sum.
- **Fast record decoding.** `app/pb.py` patches the SDK's datetime and
  camel-to-snake helpers with `datetime.fromisoformat` and a lowercase fast
  path, keeping the original fallbacks for unusual values.
- **Trimmed queries.** Plan/trainee lookups skip relation expansion when the
  caller only needs identifiers and verify ownership once for update/delete.
- **Static assets.** `/static/*` skips tenant resolution and is served with
  `Cache-Control: public, max-age=31536000, immutable`. `CachedStaticFiles`
  serves precompressed `.br`/`.gz` siblings when the client accepts them, with
  matching ETags; URL correctness comes from `ASSET_VERSION` (`app/main.py`),
  the max mtime of `app.css`/`app.js`, which templates append as `?v=` and the
  service worker uses as its cache version.
- **Compression.** `GZipMiddleware` (800-byte threshold, level 5) compresses
  dynamic HTML; PocketBase file responses are proxied, not compressed here.
