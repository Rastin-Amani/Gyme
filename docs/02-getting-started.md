# 02 — Getting Started (Development)

**Verification status:** every command below was checked against the repository
(`package.json`, `frontend/package.json`, `frontend/vite.config.ts`,
`Dockerfile`, `app/requirements.txt`, `pyproject.toml`, `Makefile`). The
frontend workspace is built with Vite (`npm run dev` / `npm run build`).

---

## Prerequisites

| Tool | Requirement | Evidence |
| --- | --- | --- |
| Python | 3.11+ | `pyproject.toml` targets `py311`; Docker image is `python:3.11-slim` |
| Node.js + npm | Modern version supported by Vite 8 | `frontend/package.json` devDependencies (`vite ^8`) |
| PocketBase | A reachable instance you control | all data access goes through it; the Python SDK requirement is `pocketbase>=0.17.1`. The *server* version itself is not pinned anywhere in this repo — use a current release |

## 1. Python setup

```bash
python -m venv .venv
source .venv/bin/activate        # Windows: .venv\Scripts\activate
pip install -r app/requirements.txt
```

Installed stack: FastAPI, uvicorn, pocketbase (SDK), Jinja2, python-multipart,
python-dotenv, pydantic-settings, requests, pandas,
openpyxl, structlog.

## 2. Frontend assets

The UI is server-rendered Jinja2 enhanced with Svelte 5 islands and
shadcn-svelte + Tailwind CSS 4, built by Vite from `frontend/`:

```bash
npm --prefix frontend install
npm run build     # one-off build → app/static/app.{css,js} + app/static/assets/*
# or
npm run dev       # Vite dev server while developing
```

Vite config (`frontend/vite.config.ts`) + `frontend/scripts/copy-build.mjs`:

- Tailwind scans `app/templates/**` and `frontend/src/**` (`@source` in `frontend/src/app.css`).
- JS entry is `frontend/src/main.ts` → published as `app/static/app.js`; CSS as `app/static/app.css`; islands split into hashed chunks under `app/static/assets/`.
- `copy-build.mjs` also writes `.br`/`.gz` siblings and cleans stale hashed chunks while keeping fonts/licenses.

Prebuilt `app/static/app.css` and `app/static/app.js` are committed, so the
server runs even without a frontend build — but rebuild whenever templates or
frontend sources change, otherwise styles/islands go stale.

## 3. Configure environment variables

Five environment variables exist (there is no committed `.env.example`):

| Variable | Default | Meaning |
| --- | --- | --- |
| `PB_URL` | `http://127.0.0.1:8090` in dev; required in production | PocketBase base URL used by every request (`app/pb.py`). Production fails fast if it is unset |
| `ENV` | `dev` | `production` hides Swagger docs + `/debug/*` routes and switches logging to JSON |
| `ALLOWED_HOSTS` | *(unset)* | Optional comma-separated host allowlist enabled via Starlette `TrustedHostMiddleware` (`app/main.py`) when non-empty |
| `MANAGED_CLOUD` | *(off)* | Managed-cloud only: enables tenant status gating and plan limits. Leave unset for self-hosted installs |
| `CLOUD_PORTAL_URL` | `https://app.gyme.cloud` | Managed-cloud only: base URL for owner billing links (`/dashboard/billing`) |

> **`.env` files are not loaded.** `python-dotenv` is installed but never called.
> Export variables in your shell or process manager:
>
> ```bash
> export PB_URL="http://127.0.0.1:8090"
> # export ENV=production   # only for prod-like runs
> # export ALLOWED_HOSTS="yourgym.local,app.yourgym.ir"
> ```

## 4. Prepare PocketBase

The collection schema and API rules live in `pb_migrations/`. PocketBase applies
them on startup when pointed at this repository's migrations directory; see
[06-configuration-deployment.md](06-configuration-deployment.md) for field-level
detail. The collections are `tenants`, `users`, `trainees`, `plans`,
`training_items`, `diet_items`, `steroid_items`, `progress_logs`, and
`plan_progress`. (`leads` is only written by the separate marketing application,
not by this app.)

Minimum to boot a usable gym:

1. Apply the migrations in `pb_migrations/` (or create the collections manually).
2. Create a `tenants` record whose `domain` matches the hostname you will use,
   e.g. `yourgym.local`, and set its `name` and (optionally) `logo`/theme fields.
3. Create an owner account in the `users` auth collection linked to that tenant
   with `role="owner"` (there is no self-service signup).

## 5. Run

```bash
uvicorn app.main:app --reload          # serves http://127.0.0.1:8000
```

Then open the app **through a hostname matching a tenant domain**, e.g. add to
`/etc/hosts`:

```
127.0.0.1   yourgym.local
```

and browse `http://yourgym.local:8000`. This matters because tenancy is derived
from the `Host` header:

- Unknown host → tenant is unresolved → login attempts show
  "System error: Gym not found!" (or, in managed-cloud mode, `/status`).
- Local development also accepts `localhost` and `*.localhost` preview hosts by
  falling back to a `127.0.0.1` / `localhost` tenant record.
- `/` always redirects into the app: `/dashboard` when logged in, otherwise
  `/login` (the marketing site lives in a separate application).

## 6. Developer conveniences

- Swagger UI at `/docs`, OpenAPI JSON at `/openapi.json` (non-production only).
- Liveness probe: `GET /healthz` → `{"status": "ok"}` (never touches
  PocketBase, so it reports app state even during a PB outage).
- Locale switching: `GET /locale/{code}?next=...` (cookie + 303 redirect).
- Debug endpoints under `/debug/*` (non-production only) dump raw tenant/user/
  plan records as JSON — useful for inspecting expand behavior.
- Logs: structlog pretty console output in dev; add `req_id` and `tenant_id` to
  each line via middleware context.

## Lint, format & test

```bash
ruff check .    # line-length 100, py311 target
black .         # line-length 100
pytest -q       # or: make test  (i18n + security regression suites)
```

`frontend/` has its own `package.json` (Vite + Svelte 5 + Tailwind 4); release
notes and operator docs live under `docs/`.

## Troubleshooting setup

See [07-troubleshooting-known-issues.md](07-troubleshooting-known-issues.md)
for symptom-based diagnostics (blank styles, login failures, unknown-domain
errors, etc.).
