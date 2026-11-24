# Phase 1 — API config and the one HTTP client

**Goal:** a single, typed way to call the backend, built on native `fetch`, usable from the browser, server
components and route handlers. Nothing is migrated to it yet except as proofs; old paths keep working.

## Today

- Browser → `/api/*` (Next route handlers) via `api/requests.ts` (axios, `ResponseWithError<T>` = data or
  `{error:true,message}`), via raw `fetch('/api/…')` in ~70 files, and via TanStack Query hooks in `lib/queries/`.
- Server → Python via `PYTHON_API_URL` in `api/requests.ts` (server branch), `lib/backendFetch.ts` (retry on
  GET/HEAD, 503 fallback) and `auth/proxy-backend.ts` (signed internal identity headers from
  `lib/internalIdentity.ts`).
- Streaming: `components/chatPage/oiu/stream.ts`, `lib/openui/stream.ts`. Blobs: `requests` has a blob error
  handler (exports).
- Auth is cookie-based (Better Auth); the browser never sends a bearer token. API tokens (`x-api-key`) are for
  external clients only.

## Deliverables

### `frontend/config/env.ts`
zod schema for the env the frontend reads (`PYTHON_API_URL`, `COLLAB_PUBLIC_URL`, `NEXT_PUBLIC_*` …). Split
`publicEnv` (safe in the browser) and `serverEnv` (`import 'server-only'`). Fail fast at startup with a readable
message. Replace direct `process.env.X` reads progressively (Phase 8); route handlers keep theirs until touched.

### `frontend/config/api.ts`
```ts
export const API = {
  version: 'v1',                      // one place to switch
  browserBase: '/api',                // the BFF, same origin
  serverBase: serverEnv.PYTHON_API_URL + '/api',
} as const;

export const endpoints = {
  tags: { list: () => `/tags`, byId: (id: string) => `/tags/${id}` },
  // … one entry per domain, filled as services are written (Phase 2)
} as const;
```
- Today the URLs carry no version segment. Keep `version` in config and a `withVersion()` helper, but **do not
  add `/v1` to URLs** until the backend serves it — that would be a backend change. The switch is then one line.
- Endpoints are functions, never string concatenation in callers. No URL string appears outside this file.

### `frontend/core/http/`
| File | Contents |
| --- | --- |
| `types.ts` | `HttpMethod`, `RequestOptions` (`query`, `body`, `signal`, `headers` (internal use only), `cache`, `next: {tags, revalidate}`, `responseType: 'json' \| 'blob' \| 'text' \| 'stream'`, `retry`) |
| `errors.ts` | `ApiError` class (`status`, `code`, `message`, `details`, `requestId`), `isApiError()`; message extraction identical to `requests.ts` today (`detail` for FastAPI, `error` for route handlers, fallback `failText(status)`) |
| `client.ts` | `createHttpClient({ baseUrl, interceptors })` → `{ get, post, put, patch, delete, stream }`. Serialises query (arrays → comma string, as `normalizeQueryParams` does today), JSON body, parses by `responseType`, throws `ApiError` (TanStack Query wants throws, not `{error}` values) |
| `interceptors/` | `request` / `response` / `error` hooks, composed in order. Ship: `jsonHeaders`, `requestId` (adds `x-request-id`), `auth` (see below), `retryIdempotent` (the `backendFetch` policy: GET/HEAD retried at 250/750 ms on network error, 502, 503), `locale` (`Accept-Language` from i18n, Phase 7) |
| `browser.ts` | the browser instance (`baseUrl: API.browserBase`, `credentials: 'same-origin'`) |
| `server.ts` | `import 'server-only'`; the server instance for server components and route handlers (`baseUrl: API.serverBase`), forwards the incoming cookie/identity the way `proxy-backend.ts` does |
| `stream.ts` | SSE / chunked reader used by chat and OpenUI streams, with abort |
| `README.md` | the rules: only `core/services` imports this folder |

**Auth interceptor (browser):** on `401` → clear client session state (Phase 3 store) and redirect to
`/login?next=<current path>` (use `lib/safeNext.ts`); on `403` → throw `ApiError` with `code: 'forbidden'` so the UI
shows the permission message; never redirect from a background refetch loop more than once.
**Auth interceptor (server):** attach the signed internal identity exactly as `auth/proxy-backend.ts` does today
(move that logic into the interceptor and make `proxy-backend.ts` call it — same headers, same signature, verify with
the contract spec).

### Compatibility shim
Keep `api/requests.ts` working but reimplement it on top of `core/http/browser.ts`, converting thrown `ApiError` back
into the legacy `{error:true,message}` value. This removes axios usage behind the old API at once and lets callers
migrate one by one in Phase 2. Mark the file `@deprecated`.

### Server side
`lib/backendFetch.ts` → re-export from `core/http/server.ts` with the same signature (`Response | null`) for the
route handlers that use it. Route handlers are not rewritten in this phase.

## Tests (`core/http/*.test.ts`)
Query serialisation; JSON / blob / text parsing; error message extraction for FastAPI and route-handler shapes;
retry only on idempotent methods; 401 redirect once; abort; stream reader with chunk boundaries.

## Acceptance
- [x] `axios` imported nowhere; removed from `package.json`.
- [x] `requests.ts` callers unchanged and green (smoke + contract specs).
- [x] `backendFetch.ts` behaviour identical: it delegates to `core/http/retry` with the same policy and signature. `proxy-backend.ts` is **deliberately unchanged** (frozen BFF);
      the new `identityInterceptor` is proven to send byte-identical headers to `buildInternalIdentityHeaders` (`interceptors/identity.test.ts`), so the two can be joined later without risk.
- [x] `core/http/README.md`, `config/README.md` written.
