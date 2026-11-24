# Phase 9 — Next.js platform: rendering, caching, assets, fonts

**Goal:** use the App Router the way Next 16 intends: server components fetch, client components interact, caches are
tagged and invalidated by mutations and filters. Applied per slice during Phase 8, with the global parts done once.

> Read `frontend/node_modules/next/dist/docs/` for caching (`'use cache'`, `cacheTag`, `cacheLife`, `revalidateTag`,
> `updateTag`), `proxy.ts`, `next/font`, `next/image`, `loading.tsx`, `<ViewTransition>` before implementing. Next 16
> APIs differ from 13–15.

## Rendering

- **Server component by default.** `'use client'` only on the leaf that needs state, effects, browser APIs or event
  handlers. Today 288 files are client; target: pages, layouts, feature view shells and static parts are server.
- **Heavy reads on the server:** a page prefetches its main queries with the **server service** into a per-request
  `QueryClient` and passes `dehydrate()` to `<HydrationBoundary>` (the pattern `app/layout.tsx` already uses), so the
  client hook finds the data in cache with no waterfall. Same `queryOptions` from Phase 2 on both sides.
- **Streaming:** wrap slow sections in `<Suspense>` with the skeleton the section already shows; `loading.tsx` per
  route group (the liquid-motion rule requires an immediate answer to a click).
- **Errors:** `error.tsx` per route group using the ui `ErrorState`; `not-found.tsx` where ids are routed.
- **Server-only code** (`lib/server/**`, `lib/prisma.ts`, `core/http/server.ts`, server services) imports
  `server-only`.

## Caching and invalidation

The app is per user and per tenant, and today nothing is cached on the server beyond the request. Two layers:

1. **Client (TanStack Query)** — the main cache. Filters are keys; mutations invalidate keys (Phase 2). This covers
   "invalidate on filter or mutation" for everything interactive.
2. **Server data cache** — only for reads that are expensive and shared within a tenant (e.g. catalogue metadata,
   pack definitions, module lists): `'use cache'` + `cacheTag('tenant:<id>:<domain>')` in the server service. Since
   the mutations go through `app/api` route handlers, the invalidation call (`revalidateTag` / `updateTag`) goes in
   the route handler after a successful write. **That is an edit to `app/api/**`** — it does not change the API
   contract, but list every such handler in the slice PR and get the owner's OK before adding the first one. Never
   cache anything user-specific or permission-filtered under a tenant-wide tag.
3. After a client mutation that a server component's output depends on, call `router.refresh()` in the mutation's
   `onSuccess` (or rely on (2) when tagged).

## Images, logos, fonts

- **Assets:** `public/brand/` (logos — the top bar logo, favicon), `public/images/`, `public/agents/`,
  `public/nodes/`, `public/voice/` stay as static assets with a README; component-used SVG icons go to
  `components/icons` (Phase 6); `assets/images/placeholders.tsx` → `components/illustrations/`; delete `assets/`.
- Replace the 9 raw `<img>` with `next/image` (width/height or `fill` + `sizes`); organisation brand logos uploaded
  at runtime: `next/image` with `remotePatterns`/`unoptimized` as the source requires.
- **Fonts:** today `next/font/google` in `app/layout.tsx` (Geist, Geist Mono, IBM Plex Sans Arabic, Inter Tight).
  Move the definitions to `core/theme/fonts.ts` exporting the CSS variables used by `tokens/font.ts`. Recommended:
  self-host with `next/font/local` from `app/fonts/` (no build-time Google fetch, works offline / air-gapped —
  check the Docker and Helm builds: if they already build offline successfully, either works). `display: 'swap'`,
  only the weights used (grep the CSS), `preload` only the Latin text font and Arabic on Arabic pages.
- **Heavy libraries load on demand** with `next/dynamic` / `import()`: `sigma`, `graphology`, `d3-force`
  (exploration), `@xyflow/react` (flow explorer), `docx`, `exceljs`, `pptxgenjs` (exports — import inside the click
  handler), Tiptap + Yjs + Hocuspocus (canvas), `@rjsf/core` (forms), `@dnd-kit` (boards).
- `next.config.ts`: keep the security headers, SVGR rule and OpenUI alias; add `experimental.optimizePackageImports`
  only for packages that benefit (measure).
- **Metadata:** `generateMetadata` per route (translated titles) instead of a single global title.

## Acceptance
- [ ] Client component count and first-load JS per route recorded against `baseline.md`; both down, none up without a
      reason in the slice PR.
- [ ] No raw `<img>`; fonts in `core/theme/fonts.ts`; `assets/` deleted.
- [ ] Every route group has `loading.tsx` and `error.tsx`.
- [ ] No tenant-wide cache entry contains user-specific data (review list in `core/services/README.md`).
