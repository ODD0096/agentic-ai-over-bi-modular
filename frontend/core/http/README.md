# core/http

The one way the frontend calls a backend. Built on native `fetch`; works in the browser, in server components and in route handlers.

## Structure

| File            | What it is                                                                                                                                                            |
| --------------- | --------------------------------------------------------------------------------------------------------------------------------------------------------------------- |
| `client.ts`     | `createHttpClient({ baseUrl, interceptors, retry })`: `get / post / put / patch / delete / request / stream`. Throws an `ApiError` for anything that is not a success |
| `errors.ts`     | `ApiError` (`status`, `code`, `message`, `details`, `requestId`); the message is the server's `detail` or `error`, else a plain sentence from `lib/failText`          |
| `query.ts`      | query-string and URL building (arrays become one comma-separated value; missing values are left out)                                                                  |
| `retry.ts`      | `fetchWithRetry` and the `BACKEND_RETRY` policy (reads are repeated twice on a lost connection or a 502/503; writes never)                                            |
| `interceptors/` | `requestId`, `unauthorized` (browser: a 401 sends the person to sign in, once), `identity` (server: the signed identity headers)                                      |
| `browser.ts`    | `browserHttp`: the BFF on the same origin, cookies sent                                                                                                               |
| `server.ts`     | `createServerHttp({ userId })`: straight to the Python API, signed, reads retried. `server-only`                                                                      |
| `stream.ts`     | `readTextChunks`, `readLines`, `readSse` for streamed answers                                                                                                         |

## Rules

- **Only `core/services` imports this folder.** A component or hook never calls `fetch`, never builds a URL, never sets a header; it calls a service.
- Paths and the API version live in `config/api.ts`, not here and not in a service.
- Headers are the client's business. A service passes none; the interceptors add the request id and the identity.
- The server client is created per request (the identity carries a timestamp that ages out) and is imported from `core/http/server`, never from the barrel.
- The old `api/requests.ts` wrapper and axios are gone: every shared call goes through a service. Feature-local fetch wrappers (`components/fpa/api.ts`, `work`, `projects`, `tasks`) move onto services in Phase 8.

## Why

One place decides how a request is built, how it fails and what the person is told. Auth, retries, request ids and a later API version
are changed once. A component that does not know about URLs or headers cannot get them wrong, and a backend switch is a config edit.

## How to add

- **A new interceptor:** a `{ request?, error? }` object in `interceptors/`, added to `browser.ts` or `server.ts`, with a test.
- **A new endpoint:** not here. Add it to `config/api.ts` and call it from a service in `core/services`.
