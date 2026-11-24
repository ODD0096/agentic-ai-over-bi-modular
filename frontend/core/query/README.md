# core/query

The client-side cache setup for TanStack Query: how the client is made, how it is provided, and every key.

## Structure

| File                | What it is                                                                                                                                           |
| ------------------- | ---------------------------------------------------------------------------------------------------------------------------------------------------- |
| `queryClient.ts`    | `makeQueryClient()` (defaults: a minute of freshness, one retry, none for a 4xx) and `getQueryClient()` (one per server render, one per browser tab) |
| `QueryProvider.tsx` | mounts the client at the root so a list read on one page is not read again on the next                                                               |
| `keys.ts`           | `queryKeys`: every key in the app, grouped under one root per domain                                                                                 |

## Rules

- No `queryKey: [` literal outside `keys.ts`. The key is what makes two components one request, and what the layout prefetches under.
- A server render gets its own client, so one request's data is never served to the next user. The browser keeps one for the life of the tab.
- Keep a key stable: the root layout prefetches under it and the browser subscribes under it, so renaming one splits the cache. `keys.test.ts` pins the current keys.
- Key anything account-specific by the account (`zones.list(userId)`).

## Why

One cache with predictable keys is what lets a page open with its data already loaded and a write refresh exactly what it changed.

## How to add a key

Add it under its domain's root in `keys.ts` (`const FOO = ['foo'] as const`, then `queryKeys.foo.list()`), add a line to `keys.test.ts`, and use it from the domain's `*.queries.ts`.
