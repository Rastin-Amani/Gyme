# Gyme: Agent Instructions

## Commands (Exact)

### Setup
```bash
# Python
python -m venv .venv
source .venv/bin/activate  # Linux/macOS
.venv\Scripts\activate   # Windows
pip install -r app/requirements.txt

# Node (for Vite frontend build)
npm --prefix frontend install
```

### Dev
```bash
# Start FastAPI (uvicorn)
uvicorn app.main:app --reload

# Start Vite dev server (parallel terminal, live CSS/JS)
npm run dev
```

### Build
```bash
# Build static assets (Vite → app/static/app.css + app.js + assets/*)
npm run build
```

### Test
```bash
make test     # = pytest -q
pytest        # run directly, fine too
```

### i18n (multilingual)
```bash
make i18n-extract        # refresh app/locales/messages.pot
make i18n-add LOCALE=de  # new catalog (also enable in app/i18n.py)
make i18n-update
make i18n-compile
pytest tests/test_i18n.py
```

### Lint/Format
```bash
# Ruff (lint)
ruff check .

# Black (format)
black .
```

## Architecture

### Stack
- **Backend**: FastAPI (Python 3.11+)
- **Frontend**: Jinja2 SSR pages + Svelte 5 islands (shadcn-svelte, Tailwind CSS 4), built with Vite
- **Templates**: Jinja2 (locale-aware date filters; `_` / `ngettext` gettext)
- **DB**: PocketBase (via SDK)
- **i18n**: gettext catalogs under `app/locales/` (default locale **en**, which is also the source of msgids; `es`/`tr`/`hy`/`ru` also enabled; all locales are LTR)

### Key Directories
```
app/
├── routes/       # FastAPI routers (feature-organized; user/ subfolder for trainee area)
├── services/     # Business logic: PocketBase queries, auth, filters, tenant scoping
├── static/       # Built assets (app.css, app.js, hashed assets/*, fonts, sw.js)
├── templates/    # Jinja2 templates (base, layouts, pages, forms, modals, components)
├── main.py       # FastAPI app setup
├── middleware.py # TenantMiddleware
├── security.py   # Auth cookies, sanitizers, allowlists, validators
├── i18n.py       # Locale registry + gettext plumbing
└── templates.py  # Jinja2 env (globals + locale-aware filters)
frontend/
├── src/main.ts   # Runtime: modals, tabs, DELETE fetch, toasts, motion
├── src/islands.ts # Svelte island registry ([data-island] mount points)
├── src/lib/components/islands/  # Svelte 5 islands (ToastHost, forms, pickers)
├── src/lib/components/ui/       # shadcn-svelte primitives
├── src/app.css   # Paper & Pine tokens + component CSS (Tailwind 4)
└── scripts/copy-build.mjs       # Publishes dist → app/static (+ .br/.gz)
pb_migrations/    # PocketBase collection schema + API rule migrations
```

### Entry Points
- **FastAPI**: `app.main:app`
- **Templates**: `app/templates.py` (Jinja2 env + `_`/`ngettext`/`locale` globals + locale-aware filters)
- **Static**: `frontend/src/main.ts` + `frontend/src/app.css` (Vite inputs) → `app/static/app.js` + `app/static/app.css` + `app/static/assets/*`

### Quirks
- **Dates**: `loc_year` / `loc_date` filters in `templates.py` (also aliased `jalali_year` / `jalali_date`) render Gregorian dates via Babel (fallback `%Y-%m-%d`).
- **Swagger**: Disabled in production (`ENV=production` / `IS_PROD`).
- **Tenant Middleware**: Applied globally via `TenantMiddleware`; `GET /healthz` is served before any PocketBase call.
- **Auth cookie**: `pb_auth` via `app/security.set_auth_cookie` — `Secure` conditional on prod/https; login rate-limited 5 attempts/5 min per IP+identity+tenant.
- **Vite**: builds to `app/static/app.css` + `app/static/app.js` + hashed `app/static/assets/*` (committed; Python runs without Node).
- **UI islands**: `[data-island]` elements mount Svelte 5 components from `frontend/src/islands.ts`; props are localized in Jinja via `data-props` JSON. No HTMX/Alpine/DaisyUI.

## Constraints
- **Python**: 3.11+ (per `pyproject.toml`).
- **Node**: Required to rebuild static assets (Vite).
- **Env Vars**: `PB_URL`, `ENV` (`production` disables Swagger/docs), optional `ALLOWED_HOSTS` (TrustedHostMiddleware allowlist).
- **PocketBase**: Must be running (version ≥0.17.1) with `pb_migrations/` applied and a `tenants` record matching the request hostname.

## Workflow Order
1. **Setup**: Python venv + Node deps.
2. **Dev**: Run `uvicorn` + `npm run dev` in parallel.
3. **Build**: `npm run build` before deployment (regenerates `app/static/app.{css,js}`).
4. **Test**: `make test` (i18n + security regression suites).
5. **Lint**: `ruff check .` + `black .` (order irrelevant).

## Gotchas
- **Tailwind**: Vite + `@tailwindcss/vite`; edit `frontend/src/app.css`, rebuild with `npm run build`. Templates are scanned via `@source`.
- **Jinja2 Filters**: Must be registered before template rendering.
- **New accounts**: the initial password is random and shown **once** in the success toast when the account is created — copy it then. It cannot be retrieved later; staff reset it via PocketBase admin.
- **PocketBase**: No local mock → must be running for full functionality.
- **Frontend deps**: installed under `frontend/package.json`; root `npm run dev|build` proxies there.

## References
- `pyproject.toml`: Ruff/Black config.
- `frontend/package.json`: Vite + Svelte 5 + Tailwind 4 scripts (`dev`, `build`).
- `frontend/src/app.css`: Paper & Pine design tokens and component styles.
- `Makefile`: test + i18n targets.
- `app/requirements.txt`: Python deps.
- `app/templates.py`: Jinja2 env + locale-aware date filters.