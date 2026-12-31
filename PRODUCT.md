# Product

<!-- impeccable:product-schema 1 -->

## Platform

web

## Users

Primary: gym owners and coaches running a small gym — they manage trainees, build training/diet/medication plans from reusable templates, and log body-metric progress with photos. Secondary: trainees on their phones following the "Today" slice of each plan and tapping Done daily. All authenticated, multilingual (en default + es/tr/hy/ru), mobile-first PWA installed per gym.

## Product Purpose

Multi-tenant gym coaching platform: each gym gets its own branded installable web app where staff deliver plans and trainees execute them daily. Success = coach creates plan in minutes, trainee understands today's work in seconds and marks Done without friction.

## Positioning

Hostname-resolved tenant gyms with per-gym branding, PWA install, and server-rendered Jinja2 pages enhanced with small Svelte 5 islands — not a generic fitness SaaS dashboard.

## Operating Context

Coaches work on desktop/mobile between sessions; trainees check phones at the gym or kitchen. Workflows: trainee list/search/filter → trainee detail → plans/items → progress logs; trainee Today tabs (diet/training/steroid) → Done. Offline banner + service worker cache; PocketBase backend (tenants, users, trainees, plans, items, progress_logs).

## Capabilities and Constraints

Routes: /dashboard, /trainees(+/new, /search, /filter), /plans(+templates), /coaches, /profile, /user/dashboard, /user/plans, /user/profile, /login, /locale, /status. Full-page form posts redirect with one-shot flash toasts; native `<dialog>` modals load server-rendered partials; Svelte 5 islands hydrate rich fields, toasts and progress-log entry — the backend remains the source of truth. Constraints: preserve form names, i18n msgids and PocketBase contracts; Paper & Pine tokens in `frontend/src/app.css`; build assets with Vite from `frontend/`.

## Brand Commitments

Paper & Pine: "quiet ledger, calm paper, deep pine". Paper #fbfbf8, card #ffffff, canvas #dfe4dd, ink #141916, pine #1a4a3b (the single action color — CTAs, active states, focus, selection), accent #e8eed6, sulfur #dbe6b4. Self-hosted Bricolage Grotesque (display), Schibsted Grotesk (body/UI) and IBM Plex Mono (labels), with Noto Sans Armenian fallback; media-query dark scheme. Flat: 1px hairlines, 2–3px radii, no gradients/glass; only transient overlays (menus/dialogs/toasts) cast shadows. Hairline ledger rows, KPI strip, segmented pine tab rail. Source of truth: `frontend/src/app.css` and `DESIGN.md`.

## Evidence on Hand

Live templates under app/templates (base, layouts/dashboard, owner dashboard/trainees/plans/coaches/profile, user Today/plans/profile, login, status). Design tokens in `frontend/src/app.css`; built assets in `app/static/`. No new copy claims; demonstration data stays synthetic.

## Product Principles

1. Today-clarity first: the trainee's next action is visible in seconds.
2. Server truth, instant feedback: every tap answers locally, settles from server.
3. Flat forge: hierarchy from surface contrast and type, never shadows or zoom.
4. One accent, one job: pine means actionable; everything else stays calm.
5. Thumb-first: 44px targets, sticky actions, safe-area dock on every screen.

## Accessibility & Inclusion

WCAG AA contrast, visible 2px focus rings, semantic tabs/lists/forms, keyboard-operable dock and native dialogs, prefers-reduced-motion and prefers-contrast handling, LTR-only locales.
