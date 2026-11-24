# Phase 3 — Client state (Zustand)

**Goal:** one clear home for every piece of state.

## The rule

| State | Where |
| --- | --- |
| Anything that comes from the backend | TanStack Query (Phase 2). Never copied into a store. |
| URL-worthy UI state (filters, tab, period, selected id, page) | the URL (`searchParams`), read with a typed `useFilters()` helper; this is also what server components read |
| Cross-component UI/session state (sidebar collapsed, theme, text size, zoom, language, display currency, open pop-up, breadcrumbs) | Zustand stores in `core/store/` |
| Local component state (input value, hover, open/closed of one menu) | `useState` |
| Dependency injection (query client, i18n messages, tenant) | React context providers |

## Deliverables

- `core/store/createStore.ts` — wrapper around `zustand` `create` with `devtools` (dev only) and a `persist` option
  that writes **cookies** (not localStorage) for values the server must render (`ff_theme`, `data-zoom`,
  `data-text`, language) — the root `CLAUDE.md` says these are cookies rendered by the server on `<html>`.
- Stores (one file each, typed state + actions, selectors exported):
  - `ui.store.ts` — sidebar collapsed, active pop-up id, command palette open.
  - `preferences.store.ts` — theme, text size, zoom, language, display currency (today spread over
    `lib/personal/usePersonal`, the language toggle, `CurrencyLayer`, cookies read in `app/layout.tsx`). The server
    keeps reading the cookies; the store is initialised from the server values (pass them from `layout.tsx` into a
    `StoreHydrator`) so there is no flash.
  - `session.store.ts` — the resolved user summary and permissions (from Phase 4's facade); cleared by the 401
    interceptor (Phase 1).
- `contexts/BreadcrumbContext.tsx` → `ui.store` breadcrumbs (or keep as context if it is set by layouts only — decide
  by reading its consumers; document the choice in `core/store/README.md`).
- `lib/tenant/context.tsx` stays a context (injection of server-resolved tenant), moved to `core/tenant/`.

## Rules
- Select narrowly: `useUi((s) => s.sidebarCollapsed)`, never the whole store.
- No store imports `core/http`; async work happens in hooks/services.
- Stores are created per request on the server only if read there — prefer: stores are client-only, server reads
  cookies.

## Tests
Each store: actions change state; persisted keys write the right cookie; hydrator sets the initial state.

## Acceptance
- [ ] `zustand` added; stores in place; theme/language/zoom/text/currency read from `preferences.store` everywhere.
- [ ] No hydration warnings (dev console), no theme or language flash (the first server-rendered HTML already carries `data-theme`, `data-zoom`, `data-text`, `lang` and `dir`).
- [ ] `core/store/README.md` documents the table above.

## Progress (24 Nov 2026) — partly done

**Done:** `core/store/` with a per-request `preferences` store (theme, zoom, text size, language) provided from the root layout, which feeds it the values it already read from the cookies. `UserMenu`,
`LanguageToggle` and `AdminShell` use it; the duplicated cookie-and-`<html>` code (theme and language were each written in two places) is gone, and the `initialTheme` prop with it. Tests: the store
(6) and a browser flow (`preferences-flow.spec.ts`: instant apply, cookie, reload, language to right-to-left).

**Not done (per slice, Phase 8):** the other 14 files that read and write `localStorage` by hand (chat history flag, tasks view, canvas width, Studio help, data-tree open state, renderer map and so on) are
feature-local and move with their slices onto a persisted store; the display-currency preference (`CurrencyLayer`, `lib/personal`) moves with the Phase 7 formatters; the 5 remaining React contexts stay
contexts (they inject dependencies, not state that changes often).
