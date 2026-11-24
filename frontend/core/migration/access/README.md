# core/migration/access

Roles, resources, actions and the role-to-permission policy, in one place. It is a **migration package**: today it wraps what the frontend hard-codes, so that the day the backend serves the policy, only `getAccessPolicy()` changes.

## Structure

| File           | What it is                                                                                                             |
| -------------- | ---------------------------------------------------------------------------------------------------------------------- |
| `roles.ts`     | the `Role` enum (`Admin`, `Viewer`) and `isRole()`                                                                     |
| `resources.ts` | the permission vocabulary (`applicationStatements`), `Resource` and `Action` constants, and the request and role types |
| `policy.ts`    | `staticPolicy` (the checked `auth/access.json`) and `getAccessPolicy()`, the one place the policy is obtained          |
| `can.ts`       | `can(policy, role, request)`: the pure check, "and" semantics, identical to the server's                               |
| `useCan.tsx`   | `useCan(request)` and `<Can do={...}>` for the browser (reads the Better Auth session)                                 |
| `MIGRATION.md` | what is temporary and how to switch to a backend-provided policy                                                       |

## Rules

- Never write a role or resource as a string. Use `Role.Admin`, `Resource.Tag`, `Action.Manage`.
- Import from `@core/migration/access` for the pure parts. Import `Can` and `useCan` from `@core/migration/access/useCan`: they need the browser session, so the barrel stays free of them (the server's `auth/auth-access.ts` imports from here).
- Hiding a control is not security. The route handlers enforce every permission with `auth/permissions.ts`; `Can` only keeps people from seeing buttons they cannot use.
- `auth/access.json` stays where it is: the Python API's generator (`dev_tools/generate_permission_resource.py`) reads it as the source of truth.

## Example

```tsx
import { Action, Resource } from '@core/migration/access';
import { Can } from '@core/migration/access/useCan';

<Can do={{ [Resource.Tag]: [Action.Manage] }}>
	<Button onClick={createTag}>{t('tags.create')}</Button>
</Can>;
```

## Why

One vocabulary, one check and one source of the policy mean the UI and the server cannot drift: a test asserts that `can()` answers exactly what the server's `authorize()` answers for every role, resource and action.
