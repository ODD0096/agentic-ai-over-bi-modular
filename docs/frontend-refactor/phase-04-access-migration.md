# Phase 4 — RBAC / ACS migration package

**Goal:** collect every hard-coded role, resource, action and permission map in one package with one facade, so
that later the facade fetches the policy from the backend and nothing else changes.

## Today
- `enums/auth.ts` — `Role` (`admin`, `viewer`).
- `auth/access.json` — role → resource → actions (e.g. `catalog: ['read','edit']`).
- `auth/auth-access.ts` — builds Better Auth `ac` and `roles` from it (used by `auth/auth-client.ts` and the server).
- `auth/permissions.ts` — `userCan(user, request)`; `auth/with-auth.ts`, `auth-guards.ts`, `exact-admin.ts`,
  `platform-admin.ts`, `tenant-scope.ts` — server checks.
- `dev_tools/generate_permission_resource.py` — generator for resources (read it: the generated output must land in
  the new package).
- Module/entitlement access (root `CLAUDE.md`, "Access") is a **target** backend migration; this phase does not
  implement it, only prepares the seam.

## Deliverables — `frontend/core/migration/access/`

| File | Contents |
| --- | --- |
| `roles.ts` | `Role` enum (moved from `enums/auth.ts`) |
| `resources.ts` | `Resource` and `Action` enums / const unions derived from `access.json` — no more `'catalog'` strings |
| `policy.json` | `access.json` moved here unchanged |
| `policy.ts` | `AccessPolicy` type; `getAccessPolicy(): Promise<AccessPolicy>` — today returns the static JSON; **this is the one function that later becomes a backend fetcher** |
| `can.ts` | `can(policy, role, request)` pure check (what `userCan` does) |
| `useCan.ts` | client hook: `useCan({ catalog: ['edit'] })` reading the session store (Phase 3) |
| `Can.tsx` | `<Can do={{ catalog: ['edit'] }}>…</Can>` gate for UI elements |
| `MIGRATION.md` | what is temporary, the target (backend-provided policy + module grants), the steps to switch, and the list of every call site |
| `README.md` | how to use it |

- `enums/auth.ts`, `auth/access.json` become re-exports of the new files (one phase), then are deleted when no
  importer remains. `auth/auth-access.ts` imports from the package — **server authorisation behaviour must be
  identical** (the same `ac` and `roles` objects).
- Replace every literal role/resource/action string in client code with the enums (`grep -rn "'admin'\|'viewer'"`,
  and the resource names).
- UI checks that hide buttons today switch to `<Can>` / `useCan`. Server checks stay in `auth/` (backend contract).

## Tests
- Snapshot test: `roles` built from the new package deep-equals the ones built from the old JSON.
- `can()` truth table for every role × resource × action in the policy.
- `auth/bearer-claims.test.ts` still passes.

## Acceptance
- [ ] No string literal role/resource/action in `components/`, `features/`, `app/` (outside `app/api`).
- [ ] `getAccessPolicy` is the only reader of `policy.json`.
- [ ] Admin and viewer smoke runs: same pages reachable, same buttons visible (a smoke run as each role, asserting the visible nav items and buttons by role/name).

## Progress (24 Nov 2026) — done

`frontend/core/migration/access/` holds `Role`, the `Resource` and `Action` constants, the permission vocabulary, `staticPolicy`, `getAccessPolicy()`, the pure `can()` and the browser `useCan` / `<Can>`;
`MIGRATION.md` lists the steps to switch to a backend policy. `enums/auth.ts` is gone (21 importers moved). The server's `auth/auth-access.ts` builds its roles from the package.
**Deviation:** `auth/access.json` was **not** moved. The Python API's `dev_tools/generate_permission_resource.py` and its packaging test read it as the source of truth; moving it would change backend
tooling. The package wraps it instead. A test proves `can()` answers exactly what the server's `authorize()` answers for every role, resource and action. Two literal `'admin'` checks (login, org accounts) now use `Role.Admin`.
