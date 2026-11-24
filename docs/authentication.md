<!--
SPDX-FileCopyrightText: Copyright (c) 2026, NVIDIA CORPORATION & AFFILIATES.
All rights reserved.
SPDX-License-Identifier: Apache-2.0
-->

# Authentication, SSO, and API tokens

Auto-Ontology authenticates through [Better Auth](https://github.com/better-auth/better-auth)
and authorizes every call against the caller's role. Self-service sign-up is
disabled: the first account is the bootstrap admin from
`AUTO_ONTOLOGY_ADMIN_EMAIL` / `AUTO_ONTOLOGY_ADMIN_PASSWORD` (Helm: `adminEmail` /
`adminPassword`).

Every `/api/...` route resolves the caller in one place,
[`frontend/auth/resolve-user.ts`](../frontend/auth/resolve-user.ts), in this
order:

1. Browser session cookie
2. Auto-Ontology API token (`x-api-key`, or `Authorization: Bearer`)
3. OAuth bearer issued by Auto-Ontology to an MCP client
4. SSO ID token forwarded by a trusted caller: verified against the SSO provider's keys and issuer, and accepted
   only for an audience listed in `SSO_BEARER_AUDIENCES` (none listed: none accepted) and, when it carries an
   email, only if the provider marks it `email_verified` (`frontend/auth/bearer-claims.ts`; roadmap spec 0.5)

## SSO

Configure SSO under **Settings → Single Sign-On**. Register this redirect URI
with the identity provider:

```text
<APP_URL>/api/auth/sso/callback
```

## API tokens

A browser gets a session cookie; scripts, notebooks, and scheduled jobs use an
API token instead.

1. Open the user menu (top right) → **API Tokens** → **New token**.
2. Name it, optionally set an expiry (default: never), and copy the token.
   Auto-Ontology stores only a SHA-256 hash, so the token is shown once. If you
   lose it, mint a new one.

Send it as `x-api-key` (or `Authorization: Bearer <token>`) on any `/api/...`
call:

```sh
curl -H "x-api-key: $AUTO_ONTOLOGY_API_TOKEN" https://auto-ontology.example.com/api/terms
```

```python
import os
import requests

session = requests.Session()
session.headers["x-api-key"] = os.environ["AUTO_ONTOLOGY_API_TOKEN"]
terms = session.get("https://auto-ontology.example.com/api/terms").json()
```

For the streaming question API, see
[conversation-api.md](./conversation-api.md).

How tokens behave:

- **A token acts as its owner.** It has no permissions of its own; each call is
  authorized against the owner's role, as in the browser. A viewer's token can
  do what a viewer can.
- **Every authenticated route accepts it.** Any operation in
  [`openapi/auto-ontology-api.json`](./openapi/auto-ontology-api.json) that
  requires authentication works with a token.
- **Revocation is immediate.** Delete the token, or delete or ban its owner,
  and the next request returns 401.
- **Tokens cannot manage tokens.** Creating and revoking tokens requires a
  signed-in session, so a leaked token cannot mint its own successors.

## Sign-in destination and security headers

- **Where sign-in leads.** `/login?next=…` is followed only when it is a path inside the app: it starts with a
  single `/`, not `//` or `/\`, and has no control characters or backslashes
  ([`frontend/lib/safeNext.ts`](../frontend/lib/safeNext.ts)). Anything else (`javascript:…`,
  `https://other.site`) leads home. The page, the password and quick sign-in and SSO all read that one value.
- **Headers on every response** (`next.config.ts`): `X-Content-Type-Options: nosniff`,
  `Referrer-Policy: same-origin`.
- **Headers on every page** ([`frontend/proxy.ts`](../frontend/proxy.ts)): a content security policy with a fresh
  nonce per request (`script-src 'self' 'nonce-…' 'strict-dynamic'`; Next puts the nonce on its own scripts),
  `connect-src` limited to the app and the collaboration websocket, `object-src 'none'`,
  `frame-ancestors 'none'`, `X-Frame-Options: DENY`, and violations reported to `/api/csp-report` (logged as
  `[csp] …` by the frontend). Styles keep `'unsafe-inline'`: server-rendered style attributes cannot carry a
  nonce. HSTS (`max-age=31536000; includeSubDomains`) is sent whenever the browser's host is not `localhost`.
- **Answer widgets** run in a sandboxed frame (`sandbox="allow-scripts"`, an opaque origin) that loads
  `/oiu-frame`, an empty host page with the widget's own policy (pinned chart libraries from
  `cdn.jsdelivr.net` only, no connections elsewhere) and `frame-ancestors 'self'`. The page posts the widget's
  document into it. A `srcdoc` frame would inherit the app's policy and could not run the widget.
- Zod is set to `jitless` in the browser (`frontend/lib/zod-jitless.ts`) so its one-time `eval` probe does not
  trip the policy.

## Demo sign-in

The login page can list demo accounts and sign in with one without a password (`app/api/dev-login`), for local
demos only. It is off by default (`QUICK_LOGIN` unset): both routes answer 404. `QUICK_LOGIN=1` turns it on; on a
production build (`NODE_ENV=production`, which the Docker stack is) it also needs `QUICK_LOGIN_PRODUCTION_BUILD=1`.
Nothing the browser sends, such as the `Host` header, decides it (`frontend/lib/quickLogin.ts`; roadmap spec 0.5).
