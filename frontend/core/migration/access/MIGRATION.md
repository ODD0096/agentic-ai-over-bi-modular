# Migration: the access policy moves to the backend

## Today (temporary)

- The policy is the bundled file `frontend/auth/access.json`. The Python API reads the same file (through `dev_tools/generate_permission_resource.py`, which writes `auto_ontology/server/users/access.json`), so the two sides agree by construction.
- The vocabulary (`applicationStatements`) is declared in `resources.ts`, because Better Auth needs literal action types at compile time.
- `getAccessPolicy()` returns the bundled policy.
- The server checks with Better Auth roles built from the same policy (`auth/auth-access.ts`, `auth/permissions.ts`). A test (`access.test.ts`) proves `can()` and the server agree.

## Target

The backend owns roles, resources, actions and the per-user and per-module grants (see the root `CLAUDE.md`, "Access", and `docs/architecture/COMPANY_BRAIN_MODULAR_PLATFORM_AND_ACCESS.md`). The frontend asks for them.

## Steps to switch

1. Backend: serve the policy, for example `GET /api/access/policy`, returning `{ roles: { admin: { tag: ['read', 'manage'] }, ... } }` (and, once module grants exist, the signed-in person's own effective grants).
2. Add `endpoints.access.policy()` to `config/api.ts` and an `accessService` in `core/services/access`.
3. Change `getAccessPolicy()` in `policy.ts` to call the service. Keep `staticPolicy` as the fallback while the endpoint is rolled out, then delete it.
4. Load the policy once in the root layout (server) and hand it to a small provider so `useCan` reads it without a session round trip.
5. Replace `Role` string columns with whatever the backend returns (module grants are not roles); `Can` and `can()` keep their signature.
6. Remove `auth/access.json` and the generator when the backend is the source.

## Call sites to revisit then

`grep -rn "useCan\|<Can\|can(" frontend` and the server checks in `frontend/auth/`. The canvas `space.role` ('viewer', 'editor') is a different concept (a per-space role) and is not part of this policy.
