# Phase 2 — Service and query layer

**Goal:** components only call hooks; hooks only call services; services only call `core/http`. Every read is a
query with a typed key, every write is a mutation that invalidates the right keys.

## Shape

```text
core/services/<domain>/
  <domain>.service.ts     pure functions: list(params, signal) / get(id) / create(dto) …  (browser or server client injected)
  <domain>.types.ts       DTOs (moved from api/types.ts and types/*)
  <domain>.queries.ts     queryOptions() factories + useX hooks + useXMutation hooks
  index.ts
core/query/
  queryClient.ts          defaults (staleTime, retry: no retry on 4xx, error → toast via a global onError)
  keys.ts                 typed key factory: keys.tags.all / .list(filter) / .detail(id)
  README.md
```

- **Services are isomorphic:** `createTagService(http)` so the same service runs with the browser client in a hook
  and the server client in a server component (Phase 9). Export ready-made `tagService` (browser) and, from a
  `*.server.ts` file, `tagServerService`.
- **Query options, not ad-hoc `useQuery`:** export `tagQueries.list(filter)` returning `queryOptions({...})`, used by
  `useQuery`, `useSuspenseQuery`, `prefetchQuery` (server) and `ensureQueryData` alike.
- **Mutations:** `useCreateTag()` → `useMutation({ mutationFn, onSuccess: () => qc.invalidateQueries({ queryKey:
  keys.tags.all }) })`. Optimistic updates only where the UI already behaves optimistically.
- **Filters:** a filter is part of the query key; changing it is a new query (cached per filter). No manual refetch.
- **Errors:** hooks surface `ApiError`; a shared `<QueryErrorState>` / toast shows `error.message`. Components do not
  build error strings.

## Migration order (each a separate commit)

1. **The existing `api/*.ts` modules (24 files, 45 importers):** analyses, analytics, apiTokens, auth, chat,
   connections, conversations, datasources, exploration, groups, invitations, modelInterchange, owners,
   pqlAnalyses, rules, search, settings, sqlAttributes, tags, terms, users, zones. These map ~1:1 onto services;
   move each, re-export from the old path for one phase, update importers, then delete.
2. **`lib/queries/*` (connections, owners, tags, zones) and `lib/tags.ts`** → `<domain>.queries.ts`.
3. **The 28 TanStack Query files** — replace inline `useQuery({queryKey:['x'], queryFn: () => fetch…})` with the
   domain hooks.
4. **Raw `fetch()` in client code (~70 files)** — done per feature in Phase 8, because each needs a new service.
   Inventory them now in `docs/frontend-refactor/fetch-inventory.md` (file, URL, method, used for) so Phase 8 has a
   checklist. Biggest groups: `components/admin` 15, `components/chatPage` 14, `components/packs` 6, `lib/voice` 4,
   `components/testsPage` 4, `components/eclRiskPage` 4, `components/canvas` 3.
5. **`components/packs/prefetch.ts` and `dashboardQuery`** — keep behaviour (root `CLAUDE.md` liquid-motion rule:
   dashboard figures from the query cache, next period prefetched while idle); re-express with `queryOptions`.

## Rules for the implementer

- Do not change any URL, method, body or response mapping while moving a call. A move is a move.
- Remove every `headers: { 'Content-Type': … }` from components (44 places) — the client sets it.
- The `ResponseWithError<T>` value style goes away as each caller migrates; callers that branch on `res.error`
  switch to `isError` / `try/catch` around `mutateAsync`.
- `QueryProvider` in `contexts/` moves to `core/query/QueryProvider.tsx`; `app/layout.tsx`'s server-side
  `dehydrate` / `HydrationBoundary` keeps working.

## Tests
Per service: a test with a stubbed `fetch` asserting URL, method, body. Per mutation hook: invalidates the expected
keys. `keys.ts` has a type test (no string keys outside the factory).

## Acceptance
- [ ] `api/` folder deleted; `lib/queries/` deleted; no `queryKey: [` literal outside `core/query/keys.ts`.
- [ ] `fetch-inventory.md` complete.
- [ ] Contract + smoke specs green; the settings (tags, zones, users), connections, terms and data pages load with their data.
- [ ] READMEs: `core/services`, `core/query`.

## Progress (24 Nov 2026)

**Done**
- `core/http/app.ts` (the isomorphic client the services use), `core/query/` (`queryClient`, `QueryProvider`, `keys`), `core/services/{types,pagination}`.
- Domains migrated end to end (service, queries and mutations, callers moved off `api/*` and `lib/queries/*`, old modules deleted): **tags, zones, owners, connections**.
  `tagService`, `zoneService`, `ownerService`, `connectionService` throw an `ApiError`; callers use `try/catch` with `plainError`.
- Endpoints for these four live in `endpoints` in `config/api.ts`; their keys in `queryKeys`.
- Import aliases (`@core`, `@config`, `@components`, `@features`, `@lib`, `@hooks`, `@test`, `@/`) set up and applied across the frontend; ESLint forbids `../`.
- Verified: `tsc`, 124 unit tests, production build, 72 smoke routes, API contract, and `e2e/tests/tags-flow.spec.ts` (create, duplicate-name message, rename, delete).

**Remaining `api/*.ts` modules** (each becomes `core/services/<domain>` the same way): analyses, analytics, apiTokens, auth, chat, conversations,
datasources, exploration, groups, invitations, modelInterchange, pqlAnalyses, rules, search, settings, sqlAttributes, terms, users.
Then the ~80 files with a raw `fetch()` (see `fetch-inventory.md`, still to write), and the other TanStack Query files that build their own keys.

**Note:** `retry` is now "one retry, never for a 4xx" (it was a flat one retry). This is the only behavioural change of the batch.
