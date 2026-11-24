# core/store

Client-side state that is shared between components, in typed Zustand stores. Server data is not here: that is TanStack Query (`core/query`).

## Where each kind of state lives

| State                                                                                     | Where                                                                               |
| ----------------------------------------------------------------------------------------- | ----------------------------------------------------------------------------------- |
| Anything from the backend                                                                 | TanStack Query, through `core/services`                                             |
| What the person chose for how the app looks and reads (theme, scale, text size, language) | `preferences.store.ts`                                                              |
| Filters, tab, period, selected id                                                         | the URL (`searchParams`), so a server component can read it and a link can share it |
| One component's own state (an input, a hover, an open menu)                               | `useState`                                                                          |
| Dependency injection (the query client, the tenant, the access policy)                    | React context                                                                       |

## Structure

| File                      | What it is                                                                                                                             |
| ------------------------- | -------------------------------------------------------------------------------------------------------------------------------------- |
| `preferences.store.ts`    | `createPreferencesStore(initial, effects)`: theme, zoom, text size, language, and their setters                                        |
| `PreferencesProvider.tsx` | creates one store per request from what the server read, and `usePreferences(selector)`                                                |
| `browser.ts`              | the page effects a store may have (cookie, `<html data-…>`, reload) so a test can replace them, and a `localStorage` that never throws |
| `index.ts`                | what the rest of the app imports                                                                                                       |

## Rules

- **A store per request, never a module-level singleton.** On the server a module is shared by every visitor, so a singleton would leak one person's choices to the next. The provider creates the store from the server's own reading of the cookies; the first client render then matches the server's.
- The cookie names and formats are the ones `app/layout.tsx` reads (`ff_theme`, `ff_zoom`, `ff_text`, `ecl_lang`). Change a name here and there together.
- Select narrowly: `usePreferences((s) => s.theme)`, never the whole state, so a component re-renders only for what it shows.
- A store never calls the network. Async work lives in services and hooks.
- A preference that cannot be remembered (blocked storage) must not break the screen: use `safeLocalStorage`, not `localStorage`.

## Why

The theme and language were each written in two places, with the cookie and `<html>` attribute handled by hand in every component. One store means one implementation, a test that proves it, and components that only say what they want to show.

## How to add a preference

Add it to `PreferencesState` and `PreferencesActions`, give it a cookie in `PREFERENCE_COOKIE` if the server renders it, add the setter's effect and a test, and read it in `app/layout.tsx` so the initial state matches.
