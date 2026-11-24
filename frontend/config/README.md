# config

Settings that say where and how the app reaches things. Nothing here renders and nothing here calls the network.

## Structure

| File     | What it is                                                                                 |
| -------- | ------------------------------------------------------------------------------------------ |
| `api.ts` | `API` (version, whether paths carry it, the browser base), `apiPath()` and `apiBaseUrl()`  |
| `env.ts` | validated environment values (`pythonApiUrl()`); a bad value fails with a readable message |

## Rules

- A URL, a host or an API version is written here once and read from here everywhere else.
- Not a secret in this folder's shared files: anything imported by browser code ships to the browser. Secrets stay in server-only modules.
- The backend's URLs carry no version segment today. `API.versionedPaths` flips that for every service at once when the backend serves `/api/v1/...`.

## Why

Switching the API (another version, another host) is a one-line edit instead of a search across components.

## How to add

Add an endpoint map entry here (Phase 2) and use it from a service; add an environment value to `env.ts` with its schema and a test.
