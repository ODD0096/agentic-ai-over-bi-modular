# core/services

One folder per backend domain. This is the only layer that calls `core/http`; everything above it (hooks, components, pages) asks a service.

## Structure

```text
core/services/<domain>/
  <domain>.service.ts   createXService(http) + a ready-made `xService`: one function per backend call
  <domain>.queries.ts   queryOptions() for reads, cache helpers, and useXMutation hooks for writes
  index.ts              what the rest of the app may import
core/services/types.ts       shared response envelopes (ListResponse, PagedResponse, ItemResponse, PageParams)
core/services/pagination.ts  pageQuery()
```

Domains: `analyses`, `analytics`, `apiTokens`, `auth`, `chat`, `connections`, `conversations`, `datasources`, `exploration`, `groups`, `invitations`, `modelInterchange`, `owners`, `pqlAnalyses`, `rules`, `search`, `settings`, `sqlAttributes`, `tags`, `terms`, `users`, `zones`. `legacy.ts` holds the transitional `settled()` wrapper (see Rules).

## Rules

- A service function returns the backend's body and **throws an `ApiError`** on failure. It never returns `{ error: true }`. A caller uses `try/catch`, or a mutation/query hook that surfaces `error`.
- A service never writes a URL, a header or a query-key. URLs come from `endpoints` in `@config/api`, keys from `queryKeys` in `@core/query/keys`.
- `createXService(http)` takes the client, so the same service runs in the browser (`appHttp`) and in a server component (a server client). Export `xService` for the browser/isomorphic default.
- A read is a `queryOptions()` object (`tagQueries.vocabulary()`), used by `useQuery`, `prefetchQuery` and `fetchQuery` alike. A write is a `useXMutation` hook that invalidates exactly the keys it changed.
- Cache helpers that splice into a list (`patchZoneList`, `addTagToVocabulary`) cancel a read in flight first and only splice into a list that is held. Their comments say why; keep them.
- Show an error with `plainError(error)` from `@lib/failText`; the service message is already a plain sentence.
- Never cache anything user-specific under a tenant-wide key. Zones are keyed by account for that reason.

- **`settled(service)` / the `*Settled` facades are transitional.** They let a large legacy screen keep its `if (res.error)` flow while it calls a service. Do not use them in new code; each is removed when its feature moves to `try/catch` or a hook.
- Streaming (`chat`) returns an `AbortController` and reports through callbacks; it never rejects.

## Why

A component that cannot see URLs, headers or status codes cannot get them wrong, and a backend change (a new version, a renamed route) is an edit to `config/api.ts` and one service. The same query options feed the server prefetch and the browser cache, so a page renders with its data already there.

## How to add a domain

1. Add its paths to `endpoints` in `config/api.ts` and its keys to `queryKeys`.
2. Write `<domain>.service.ts` (one function per call, typed envelopes) and a test that pins the URL, method and body.
3. Write `<domain>.queries.ts` for the reads and the mutations; export from `index.ts`.
4. Move the callers off `api/<domain>.ts` (replace `if (res.error)` with `try/catch`), then delete the old module.
