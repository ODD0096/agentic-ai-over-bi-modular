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

**Done — the shared `api/` layer is gone**
- `core/http/app.ts`, `core/query/` (`queryClient`, `QueryProvider`, `keys`), `core/services/{types,pagination,legacy}`, and a typed `endpoints` map in `config/api.ts`.
- Every module of the old top-level `api/` folder is now a service in `core/services/<domain>`: tags, zones, owners, connections, analytics, groups, apiTokens, invitations,
  analyses (custom), pqlAnalyses, modelInterchange, auth, users, rules, search, sqlAttributes, terms, datasources, settings (prompts, acronyms, semantic compilation,
  distinct-value probing, PII detection, visualization, SQL timeout), conversations, chat (streaming) and exploration. The `api/` folder, `requests.ts` and axios are deleted.
- Services throw an `ApiError`. Two documented exceptions keep a result shape because it is their contract: the Better Auth SDK calls (`authService`, `userService.update/remove`)
  and `userService.list`, which returns a view-model with its error inside it.
- `legacy.ts` provides `settled(service)`, a **transitional** wrapper for the big legacy screens (`TermsView`, `ExplorationView`, `DataWorkspaceView`, `DataTree`, `SinglePageComposer`, the modals
  and zone/filters screens: 53 call sites) so they keep their `if (res.error)` flow while they call a service. Facades: `datasourcesSettled`, `termsSettled`, `sqlAttributesSettled`,
  `explorationSettled`. Each is removed when its feature slice moves to `try/catch` or hooks in Phase 8 (`grep -rn "Settled"` lists what is left).
- Tests: service URL/method/body tests, `queryKeys`, `settled`, the chat stream consumer (`consumeSseStream`), and browser flows `tags-flow` and `service-flows`
  (API token, group, glossary, chat status).
- `fetch-inventory.md` lists the 128 raw `fetch()` calls still outside `core/http` (33 areas) for Phase 8.

**Not done (moved to Phase 8, per slice)**
- The feature-local API layers `components/fpa/api.ts`, `components/work/api.ts`, `components/projects/api.ts`, `components/tasks/api.ts`, `components/work/morningBriefApi.ts` and the many
  inline `fetch` calls in `components/admin`, `chatPage`, `packs`, `eclRiskPage`, `lib/voice`, `testsPage`, `personal`: they belong to their feature slices.
- Query hooks for the new domains beyond tags/zones/owners/connections (reads that today live in component state) and mutation hooks: added as each slice needs them.

**Behaviour changes in this phase (all intentional)**
- React Query retries once but never a 4xx (was: always once).
- A failed conversation delete no longer clears the sidebar as if it had succeeded.
- Error text: where the backend sends no message, the person now reads the plain sentence ("The service is not answering right now...") and no longer `API 500: Internal Server Error`.
- Acronym name checks are URL-encoded (a name containing `&` used to break the query).
