# Design — Gyme App (Paper & Pine)

The app shares the marketing site's design system: same tokens, fonts, shape
language and shared button/toast styles. Source of truth is
`frontend/src/app.css`; the built stylesheet is committed at
`app/static/app.css`. Templates and Svelte islands are scanned by Tailwind via
`@source`; the `.app-*` component classes are hand-written CSS, not a theme or
component library (DaisyUI/shadcn styles do not ship in app UI).

## Tokens (`:root` + `@media (prefers-color-scheme: dark)`)

- Surfaces: paper `#fbfbf8` (app sheet), card `#ffffff`, canvas `#dfe4dd` (outside the sheet), muted `#f0f1eb`
- Ink: foreground `#141916`, muted foreground `#5b625b`, placeholder `#676e67`, ink `#121814` / `#1b231e`, pine-surface `#174133`
- Action: primary `#1a4a3b` (hover `#123a2d`, foreground `#fbfbf6`), accent `#e8eed6`, sulfur `#dbe6b4`, sulfur-soft `#ecf2dc`
- Lines: border `#d6dad2`, input `#b9c0b7`, focus ring `#1a4a3b`
- Status: success `#256c48`, warning `#8a4b06`, destructive `#a51d14`, info `#1a4a3b`
- On-ink text: ink-foreground `#f4f2e9`, ink-muted `#c4cac1`, ink-soft `#9da69c`
- Dark scheme (`prefers-color-scheme: dark`): paper `#121815`, card `#18201b`, canvas `#0b100e`, foreground `#edf0e9`, primary `#8fc2a7` (foreground `#09140f`), muted foreground `#a7b0a6`, border `#2a342d`, input `#3a463d`
- Motion: `--duration-fast` 140ms, `--duration-base` 200ms, `--duration-slow` 320ms, `--duration-reveal` 500ms; `--ease-out` `cubic-bezier(0.2, 0.8, 0.2, 1)`, `--ease-enter` `cubic-bezier(0.22, 1, 0.36, 1)`
- Elevation: only `--shadow-pop` (transient menus/dialogs/modals/lightbox) and `--shadow-toast` (toasts). Nothing else casts a shadow.
- Radius tokens: `--radius-sm` 2px, `--radius-md` 3px, `--radius-lg` 4px. App chrome uses 2px.

## Typography

Self-hosted in `app/static/assets/` with licenses alongside and `font-display: swap`:

- **Display:** Bricolage Grotesque (variable 400–800, tight negative tracking) — page titles, card titles, brand name, KPI numbers.
- **Body/UI:** Schibsted Grotesk (variable 400–900) — body, buttons, inputs, navigation.
- **Mono labels:** IBM Plex Mono (400/500/600) — section labels, badges, metadata, table/KPI labels, uppercase tracking `0.075em`.
- **Armenian fallback:** Noto Sans Armenian appended to every stack and preloaded on `hy`.

Base head preloads Bricolage Latin, Schibsted Latin and (on `hy`) Noto Armenian.
No emphasis kickers above headings; `.section-label` and `.app-category` are
mono rules inside content.

## Shapes — The Two-Pixel Rule

Corners are near-square: 2px on buttons, inputs, cards, rows, badges, modals,
dialogs, toasts and tiles; 3px maximum for large chambers (auth brand panel is
flush inside the 2px shell). No pills except status dots and the spinner; no
gradients, glows, glass/blur headers or oversized radii. Structure is drawn
with 1px hairlines, 2px scroll/progress rules and flat tonal steps between
canvas, paper, card, muted and ink/pine surfaces.

## App Shell

- `.app-sheet` is a centered `max-width: 1320px` paper sheet with hairline side borders on wide screens, sitting on `.app-body` canvas.
- `.app-sidebar` is a sticky `100dvh`, `16.5rem` column from `1024px`, separated by a 1px rule; brand tile is 2px radius pine square with tenant logo or initial; active nav link is pine fill with paper text, hover is muted.
- `.app-header` is sticky on paper with a 1px bottom rule that darkens on scroll (`.is-scrolled`), 44px icon controls, locale menu in a `<details>` popover (`--shadow-pop`, opens down or up via `.app-locale-up`).
- `.app-main` centers at `max-width: 50rem`; mobile uses `.app-dock`, a flat bordered bottom bar with the same pine active state.
- Auth pages use `.app-auth-shell`: pine-surface brand panel (sulfur accent tile, Bricolage headline) beside the paper form panel, 2px radius, 1px border.
- Status page uses `.app-status-card` with muted top strip and `.app-progress` pine bar.

## Components

- **Buttons** — `.btn-gyme` matches marketing: 2.75rem min-height, 2px radius, 600 weight Schibsted, `0.55rem 1.05rem` padding, `translateY(1px) scale(0.98)` active over 90ms, opacity 0.55 disabled. Variants: `-primary` (pine), `-outline`, `-ghost`, `-on-ink`, `-on-ink-outline`, plus app extras `-soft` (accent), `-danger` (destructive tint → solid hover), sizes `-sm`/`-lg`, `-block`. `.app-spinner` shows on `.is-loading` / `.is-submitting`.
- **Cards & ledgers** — `.app-card` on paper/card with 1px border; `.app-card-head` ruled header; `.app-list` / `.app-row` hairline-divided rows with muted hover; `.app-stats` uses 1px gaps over a border-colored grid, `.app-stat.is-pine` for emphasis cells; `.coach-card` / `.coach-metrics` follow the same ruled grid. `.coach-summary` is an ink chamber with sulfur accent.
- **Page chrome** — `page_header`, `detail_header` and `section_title` macros in `components/ui.html` render `.page-head`/`.page-title` (Bricolage clamp 1.85–2.5rem), `.detail-head` with `.app-avatar-lg`, and mono `.section-label` rules. Page titles and subtitles are left-aligned.
- **Badges** — `.app-badge` is a 2px-radius ruled mono rectangle with 1px border; tones: default (muted), `-success`, `-warning`, `-error`, `-pine` (accent wash), `-sulfur` (sulfur fill, ink text), `-ink`.
- **Forms** — `.app-field` + `.app-label`; `.app-input`, `.app-select`, `.app-textarea` are 2.75rem, 1px `--input` border, 2px radius, 1rem text (no iOS zoom), muted focus border, destructive invalid state, muted disabled/readonly. `.app-form-grid-2/3` collapse to one column below `640px`. `.app-form-actions` stacks on mobile and right-aligns from `640px`.
- **Filter panels / logs** — native `<details>` with `.app-filter` and `.app-log`, 44px summaries, rotating chevron tiles and muted-tint bodies; no JS needed.
- **Segmented tabs** — `.app-segment` bordered rail with 2px-radius items; active item is pine fill, hover muted; `.app-tabbar-sticky` holds sticky positioning under the header.
- **Modals** — native `<dialog class="app-modal">`; `.modal-surface` is a 2px-radius card with `--shadow-pop`, max 35rem (44rem `.is-wide`), bottom sheet under 640px. Close button 32px; actions stack on mobile and right-align on desktop. Delete confirmation uses `.app-delete-warning`.
- **Date picker / phone field** — native dialog `.date-dialog` panel (2px radius, `--shadow-pop`), trigger styled as `.app-input.date-trigger`; `.phone-field-row` pairs `.phone-dial` select with `.phone-national` input.
- **Progress log** — `.metric-grid` / `.metric-card` 2px-radius cards with SVG `.metric-ring` (6px stroke, pine/semantic tone via `.tone-*`), display-weight `.metric-number`; `.photo-previews`, `.photo-preview`, `.photo-remove`, `.app-photo-grid`, `.app-photo-btn`; `.app-lightbox` native dialog with ink backdrop.
- **Alerts / notes / banners** — `.app-alert` with `-error`, `-warning`, `-success`, `-info` tinted rules; `.app-note` accent wash for notes; `.app-banner` warning-tinted subscription banner; `.offline-banner` fixed top warning chip with `--shadow-toast`.
- **Toasts** — `.toast-item` 2px-radius card with `--shadow-toast`, 1px foreground border tinted by type, `.toast-icon` square; rendered by `ToastHost.svelte` or the base fallback.
- **Empty / pagination** — `.app-empty` dashed input border, `.app-empty-icon` accent tile; `.app-pagination` bordered rail with 44px `.app-page-btn` controls.
- **Install overlay** — `.install-overlay` ink scrim + `.install-card` centered paper card with numbered `.install-steps`; icon tile and Bricolage title.

## Motion

Tokens drive all transitions. Entrances use `app-rise`, `app-fade`,
`app-sheet-up`; modals/dialogs rise over 320ms; the status bar slides
`.app-progress::after`; `.is-pending`/`.is-visible` support scroll reveals via
`data-reveal`. Hover/active feedback is a fill or 1px border shift, never zoom
or glow. `prefers-reduced-motion: reduce` disables animations, transitions and
active transforms. `prefers-contrast: more` darkens muted/border/input tokens
in light mode and brightens them in dark mode, and promotes card/field borders
to foreground.

## Rules

- **One Pine Rule** — pine is the single action color; one primary action per view. Inside ink/pine/sulfur chambers, use on-ink or ink buttons.
- **No-Float Rule** — flat surfaces everywhere; only transient overlays (menus, modals, dialogs, toasts) use the two shadow tokens.
- **Two-Pixel Rule** — no corner exceeds 3px in chrome; use rules and dividers instead of nested cards.
- **No Eyebrow Rule** — no uppercase kicker above a heading; mono labels belong to tags, indexes and data inside a component.
- **Paper First** — paper on mineral canvas, white cards on paper, ink/pine/sulfur panels for weight; never cream gradients or glass chrome.
- Keep copy in gettext msgids; pass translated props to islands. Icons come from the `icon()` registry (Lucide) or shared markup; no emoji icons.
- Preserve 44px touch targets, visible focus rings (`2px` outline, `2px` offset), `aria-current`/`aria-selected`, SSR fallbacks and reduced-motion handling.
- Dark scheme is media-query driven; there is no `data-theme` attribute or daisyUI theme.
