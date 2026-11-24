# Phase 0 (safety net): what was built

Branch `feat/p0-safety-net`, cut from `feat/harness-sidekick-rag-d0` at `f4f2d6fe`. One section per spec of
[ROADMAP-AND-SPECS.md](ROADMAP-AND-SPECS.md); the finding ids (S1 …) are those of the
[11 Nov 2026 review](2026-11-11-product-review.md). Baseline of the backend suite at the branch point:
3412 passed, 140 skipped, 18 failed (all `retrieval/kumo/tests/test_wiring.py`).

## 0.1 The Arabic dictionary (S1)

- `GET /api/i18n/dict` (and every other `/api/i18n/*` route) needs a signed-in person; the frontend route
  forwards the signed identity. The backend answers 401 without one and 403 without an organisation.
- `translation` and `dialect_text` gained `tenant_id` (additive). Their old primary keys (the English text
  alone) would let one organisation's text block another's, so they became unique indexes on
  `(tenant_id, …)`; no row was changed. The 1160 rows from before have no organisation and are never served;
  the curated `SEED` is served from code.
- Chat answers and their tables, tile bodies, answer charts and analysis text are marked `data-no-translate`;
  the Arabic layer also skips every `<table>`. `/api/i18n/translate` refuses texts over 120 characters or with
  a run of four or more digits.
- Accept: `auto_ontology/server/tests/test_i18n_tenancy.py` (12 tests: 401 on every route, 403 without an
  organisation, no row of organisation B for A, no legacy row, refusal not stored, migration keeps old rows);
  `e2e/tests/safety-net.spec.ts` (unauthenticated `GET /api/i18n/dict` is 401; Arabic mode translates the
  navigation and buttons); `e2e/tests/arabic-mobile.spec.ts` still passes (8 routes, 375 px).
- Visible change: in Arabic mode an English chat answer now stays English (the spec's choice; the model
  writes tile analyses and insights in Arabic as before). Arabic read-aloud sends sentences to the same
  route, so a sentence over 120 characters or with a long figure is spoken in English. The login page is
  no longer translated (it has no session). Both wait on decision D-D and spec 3.2.

## 0.2 Login destination and security headers (S2, S9)

- `/login?next=` goes through `safeNext` (single leading `/`, not `//` or `/\`, no control characters or
  backslashes); the redirect after an existing session, password and quick sign-in, and SSO all read that value.
- `next.config.ts` `headers()`: `nosniff` and `Referrer-Policy: same-origin` on every path. The content security
  policy needs a per-request nonce, which `headers()` cannot make, so `proxy.ts` sets it on pages, with
  `frame-ancestors 'none'`, `X-Frame-Options: DENY`, a `report-uri`, and HSTS when the host is not localhost.
- Spec detail that did not hold: the answer widgets ran in `srcdoc` frames, which inherit the page's policy, so a
  nonce-only policy would have blocked them. They now load `/oiu-frame`, a host page with the widget's own policy.
  Zod's `eval` probe is switched off (`jitless`).
- Accept: `e2e/tests/safety-net.spec.ts` (0.2): `next=javascript:alert(1)`, `https://example.com`,
  `//example.com`, `/\example.com` and `/<tab>/example.com` land on home with no dialog, also through the
  password form; the headers and a fresh nonce on Next's scripts; the frame page's own policy; 20 routes with no
  violation. The whole existing e2e suite was run against the new headers and the `[csp]` log read afterwards.

## 0.3 The organisation boundary in the frontend layer (S3, S7)

- The auth library's admin endpoints (`/api/auth/admin/*` except `has-permission` and `stop-impersonating`) answer
  403 unless the caller is a platform administrator (`frontend/auth/platform-admin.ts`, the backend's rule). The
  invitation routes (list, create, reset password, delete) and the configuration switches do the same.
  `/settings/users` sends an organisation administrator to `/admin/people`.
- `tenantId` (nullable, additive) on `Prompt`, `Acronym`, `ConversationAnalytics`; written on create (the backend
  writes it for analytics) and filtered on in every read, in the frontend routes and in the chat agent's
  `fetch_acronyms` / `fetch_custom_prompts`. `/api/analytics` returns the caller's organisation only.
- The answer-by-id route forwards the user; the backend stores the owner on `chat_page` and answers 404 to anyone
  else (401 without a person). Another person can no longer overwrite a composed page by reusing its id.
- `scripts/p0_attribute_legacy_rows.py` gives the old rows their organisation (dry run by default).
- Accept: `auto_ontology/server/tests/test_org_scope_frontend_tables.py` (agent glossary and prompts per
  organisation, analytics rows carry the organisation, owner-only answer page, no overwrite);
  `e2e/tests/safety-net.spec.ts` (0.3): as the Azirra administrator `/settings/users` leads to `/admin/people` with
  no bank account on it, the admin endpoints, a set-password call and a reset invitation for a bank user are 403,
  the analytics route has no bank row; the platform administrator lists every account and can create the reset;
  an answer page composed by the bank administrator is 404 for the Azirra administrator.
- Spec details that did not hold: there is no `frontend/app/api/users/**`; the user administration is the auth
  library's own `/api/auth/admin/*` behind the catch-all `app/api/auth/[...all]`, used by `/settings/users`.
  `Configuration` got no `tenantId`: it holds platform-wide switches keyed by name (primary key) that the ingestion
  service reads for every organisation, so per-organisation rows would not be followed; changing them became
  platform-administrator only instead. `Acronym.name` was unique overall; it is now unique per organisation, made
  in `prisma/migrate.sh` before `prisma db push` (which would refuse the new index without `--accept-data-loss`).
- Visible change: an organisation administrator can no longer invite people, change a role or reset a password
  (those reached every organisation). The backend has no organisation-scoped routes for them yet: follow-up.

## 0.4 Every backend route knows its caller and its organisation (S4, S5)

- `proxyToBackend(req, { userId })`: the identity is a required argument (43 routes changed); two server-side
  fetches that called the backend unsigned now sign.
- The identity middleware answers 401 to a request without a signed identity on every path except
  `identity.PUBLIC_PATHS` (`/api/health…`, `/openapi.json`, `/docs`, `/redoc`) and CORS preflights.
- `auto_ontology/server/scope.py`: `tenant_scope(request)` (401 without a person, 403 without an organisation)
  resolves the organisation's databases to catalogue ids and binds them to the request
  (`dal.users.set_tenant_catalog`); the DAL's zone resolver never returns more, and search bounds every object
  type the same way. `TenantScope.require(kind, id)` turns an object of another organisation into a 404 and
  records the denial. Mounted on connections, datasources, exploration, search, terms, tags, SQL attributes,
  metadata, semantic compilation and model interchange. Explicit checks on every id- or name-addressed route and
  on writes (custom analyses and SQL attributes reading another organisation's tables are taken back).
- Platform administrators only (`scope.platform_admin_only`): connection test/create/update/delete/SSO
  federation, semantic compilation trigger and reset, model import, rule create/update/delete.
- Found while checking the running app: the root layout prefetched the tag vocabulary, zones and connections on the
  server through the shared API client, which called the backend unsigned and so received every organisation's
  rows into the page state. The prefetch is removed (the browser loads them through the signed routes), and the
  two remaining server reads (`lib/server/connections.ts`) sign as the person rendering.
- Also closed: the OIU widget routes (owner kept, 404 for others, no overwrite), the plugins listing (named every
  organisation's database hosts), entity coverage (now only the organisation's connectors).
- Accept: `auto_ontology/server/tests/test_catalog_org_scope.py` (terms, search with its counts, exploration,
  connections, the catalogue tree and export, as the bank: nothing of the energy company's, 404 when named);
  `auto_ontology/server/tests/test_route_coverage.py` (328 routes: each resolves the organisation or is on the
  allow-list with a reason whose check the module shows; every non-public route answers an unsigned call with
  401); `test_signed_identity.py` updated; `e2e/tests/safety-net.spec.ts` (0.4) against the running app for both
  organisations. Live: unsigned `curl` to `/api/terms`, `/api/connections`, `/api/tenancy/me` and a reset → 401,
  `/api/health` → 200.
- Spec details that did not hold: FastAPI 0.141 keeps included routers as `_IncludedRouter` objects, so the
  coverage test walks their effective routes rather than `app.routes`; many routes outside the inherited routers
  check the organisation inside their handlers, so the allow-list is by module, with the check each must show.
- Left open: PQL analyses, text attributes and analyses have no database link and stay shared; rules are
  replayed across every organisation by the ingestion service; the ingestion service's own port (3002) has no
  identity check; SQL validation still parses against the whole catalogue (a write that reads another
  organisation's tables is refused afterwards); names unique across organisations (tags, SQL attributes, custom
  analyses) still answer 409 on a clash; the request-bound scope does not follow work handed to a separate thread
  pool by hand (FastAPI's own threadpool does carry it).

## 0.5 Credentials and privileged access (S6, S8, S10)

- Connection credentials are sealed at rest (`auto_ontology/dal/credential_crypto.py`): envelope encryption with a
  per-write data key and the master key from `CONNECTION_ENCRYPTION_KEY` (rotation: new key first). Writes without
  a key are refused; rows from before are sealed on their first read with a key; a decrypted value is never logged;
  Vault is unchanged.
- `scripts/provision_app_roles.sql`: a forecast writer per organisation's warehouse (owns schema `predictive`, no
  CREATE elsewhere, optional SELECT for the read-only role) and a non-superuser application role per store
  database (optional `take_ownership`). Forecast publishing uses `AO_WAREHOUSE_WRITER_DSN_<DB>` in one
  transaction and refuses without it (the run stays unpublished, the reason is logged); the demo reset drops the
  table as the writer. The credit-risk dashboard's warehouse reads go through `readonly_conninfo` (read-only
  session, the read-only login when configured). Store databases use `AO_APP_DSN_<DB>` when set.
- Bearer tokens: `SSO_BEARER_AUDIENCES` allow-list (empty: no bearer token accepted) and a verified email when the
  token carries one (`frontend/auth/bearer-claims.ts`).
- Demo sign-in: off by default, refused on a production build unless `QUICK_LOGIN_PRODUCTION_BUILD=1`, no `Host`
  check; disabled, both routes answer 404 (`frontend/lib/quickLogin.ts`).
- Accept: `auto_ontology/dal/tests/test_connection_encryption.py` (reads the row: no readable password; old row
  sealed on read; refused without a key; rotation; a wrong key makes the connection unusable without logging it);
  `auto_ontology/server/predict/tests/test_forecast_writer_role.py` (publishes with the writer role, all rows or
  none, cannot write outside `predictive`, fails cleanly without the role); `frontend/auth/bearer-claims.test.ts`
  (foreign audience refused, no audience configured refuses all, unverified email refused) and
  `frontend/lib/quickLogin.test.ts` (off by default, refused on a production build) with `npm run test:unit`.
  The provisioning script was run with `psql` on a throw-away database: the writer owns `predictive`, is refused
  in `public`, the read-only role reads what it publishes, the app role is no superuser and can alter its tables.
- Spec details that did not hold: the local Docker stack runs a production build, so "refused when
  NODE_ENV=production" alone would switch off the quick sign-in the demo and the e2e suite use; the explicit
  second flag keeps that possible locally (set in the local `.env`). The admin and suggestion reads named under
  "superuser reads" read the app's own store databases, not warehouses; they move to the application role when
  `AO_APP_DSN_<DB>` is set.
- Switched on in the local stack on 11 Nov 2026, after the merge into `feat/harness-sidekick-rag-d0`:
  `CONNECTION_ENCRYPTION_KEY` (the seven connection rows are sealed; a build from before this branch can no longer
  read them) and the forecast writer roles for the two warehouses publishing writes to, `pw_demo_mena_energy_001`
  and `pw_mena_ecl` (`AO_WAREHOUSE_WRITER_DSN_*`). The five Azirra source databases get no writer: nothing
  publishes into them. Checked: every connection opens from the backend and the ingestion service, the writer
  publishes through `publish_rows`, is refused outside `predictive`, and the read-only role reads what it wrote.
- Still not switched on: the application roles (the stores alter their own tables at run time; needs ownership
  moved, spec 4.2).
- Incident while testing: a first version of the encryption test listed every connection with a throw-away key and
  so sealed the seven local connection rows with it. They were restored at once (the same `postgres` credentials as
  `CONNECTION_STRINGS`, verified) and the test now reads only its own row and refuses `list_connections`.

## 0.6 CI on every branch (P3, D12)

- `.github/workflows/ci-frontier.yml`, on every push and pull request: ruff 0.16.5 over `auto_ontology`,
  `alembic`, `dev_tools`, `scripts`, `modules` (every selected rule blocks, undefined names included); the
  pytest suite against a pgvector Postgres service with the schema migrated; frontend `tsc`, `eslint`,
  `pnpm test:unit` (vitest) and `next build`; a Playwright smoke of five specs (`safety-net`, `nav`, `home`,
  `quick-login`, `branding`) against the demo stack built and seeded by `scripts/start-demo.sh` (no model needed).
  `actionlint` passes on it.
- The 27 ruff errors at the branch point are fixed (unused imports, one-line statements and ambiguous names in the
  data generators, deliberate late imports in `server/__main__.py` marked). There were no undefined-name errors
  left: the 10 November one had been fixed in `69ba8b65`.
- `pytest.importorskip("kumo_relational_client")` in the Kumo wiring tests: the 18 failures are skips now.
- `auto_ontology/server/chat/tests/test_general_answer_route.py`: the general-answer path end to end with the
  model's answer and every store stubbed; it passes with no database reachable, and fails with the 10 November
  `UnboundLocalError` when run against the router from before `69ba8b65`.
- Accept, as far as it can be checked here: the workflow has not run on GitHub (nothing is pushed; pushing to
  `handover` is the owner's call). Locally: ruff clean, and red (exit 1, F821) with an undefined name put back; the
  backend suite, tsc, eslint, the unit tests and `next build` (in the Docker build) are green; the five smoke specs
  pass against the local stack.
- Step 4 waits on decision D-F: seven workflows publish to NVIDIA's registry (`release-all`, `release-docker`,
  `release-helm` by hand; `staging-publish-chart`, `-frontend`, `-image`, `-mcp` on every push to `main`). Their
  removal is prepared as a patch in the session notes folder (`p0-0.6-step4-remove-nvidia-publishing.patch`),
  not applied.
- Decision D-F (owner, 11 Nov 2026): keep the publishing workflows for now. Step 4 stays open; the patch is kept.
