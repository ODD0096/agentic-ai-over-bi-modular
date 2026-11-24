# Phase 1a (a trustworthy analyst, specs 1.1 – 1.3): what was built

Branch `feat/p1-trustworthy-analyst`, cut from `feat/harness-sidekick-rag-d0` at `29e8ecdf`, in its own worktree
`~/tools/auto-ontology-p1`. Not pushed, not merged. One section per spec of
[ROADMAP-AND-SPECS.md](ROADMAP-AND-SPECS.md), in the order built (1.2, 1.1, 1.3); finding ids (D1 …, H4) are those of
the [11 Nov 2026 review](2026-11-11-product-review.md).

Baseline of the backend suite at the branch point: 3474 passed, 141 skipped, 1 failed
(`harness/tests/test_capabilities.py::test_smuggled_text_stays_a_string_in_postgres`, which counted every advisory
lock on the server). Fixed first, in its own commit: the test now counts only the locks of its own connections.

**How the suite is run on this branch.** The store database gets a new Alembic revision (`5d2f8a1c7e40`, two new
tables). The live database the running app uses was **not** migrated (the app runs from the main checkout and would
report its schema as not current). The suite runs against a copy: `pg_dump auto_ontology | psql p1_suite`, then
`alembic upgrade head` on the copy, then the Docker test command of Part 2 with `-e POSTGRES_DATABASE=p1_suite`. Run
against the unmigrated live database, `dal/tests/test_schema_version.py::test_reports_the_real_revision` fails, as it
should, until the migration is applied.

## 1.2 One metric registry (D2, D9, D10)

What was built (details in [docs/metrics/README.md](../metrics/README.md)):

- **Definitions over the module contract**, once per metric: `modules/<module>/metrics.yaml` for Executive, Operations,
  Commercial, Supply chain, HSE and Credit risk — 26 metrics (7 for the bank, 19 for the energy company, one of them a
  draft). Every organisation that binds a module gets its metrics; nothing is per organisation. A small expression
  grammar (columns of the entity, arithmetic, `sum/count/avg/min/max` with `FILTER`, `nullif`, `coalesce`), a `where`
  condition, a `formula` of other metrics, dimensions (own column or one join), flow or snapshot periods, daily
  averages. Checked in `metrics/definition.py` (no subquery, no other table or function).
- **Tables `metric` and `metric_version`** (Alembic `5d2f8a1c7e40`, additive; Helm `alembicRevision` bumped):
  organisation, id, name, synonyms, version, status (draft / approved / retired), owner, proposer, approver,
  approved_at, effective_from, retired_at, reason, expression or formula, unit, currency, grain, time column,
  dimensions, higher-is-better and the whole definition as JSON.
- **Registry** (`metrics/registry.py`): version 1 from the module files, overridden by the highest approved stored
  version; a draft is never used; without the store (not migrated, unreachable) the shipped definitions are in force
  and the screen says so. Owners come from the organisation's own glossary when it names one.
- **Compiler** (`metrics/compiler.py`): metric + dimensions + period + filters → one statement through the
  organisation's binding; filter values quoted; drafts and unknown dimensions refused. A fragment form for dashboard
  cards (`{{metric:<id>}}`, `{{metric_prev:<id>}}`), filtered by the dashboard's filters for the dimensions the metric
  has.
- **Conflict report** (`metrics/conflicts.py`): glossary, dashboard card tags, measure files, two modules, invalid
  definitions. Reported on Admin → Data → Metrics and by `GET /api/metrics`; never resolved silently.
- **Consumers switched**: 15 KPI-strip cards in five modules now read the registry (Executive: production, revenue,
  operating costs, operating margin, margin rate, TRIR; Field & well: oil, gas; Supply chain: crude in tanks; HSE: TRIR,
  recordable injuries, worked hours; Credit risk: ECL and its coverage, stage 2 and 3 shares, outstanding). The
  glossary rows of registered metrics are replaced by the registry's definition (`pack_meta`), so tile pop-ups,
  analyses and the chat's "what is X" read one definition, naming the warehouse table. The verification gate's
  measures are generated from the registry (`harness/measures.load`); `harness/measures/<tenant>.json` is now that
  generated output (regenerated; a test fails when stale).
- **Admin → Data → Metrics** (`/admin/metrics`): list with definition, version, owner and status; per metric the
  versions with a field-by-field diff, the compiled SQL, conflicts; propose a change with a reason; approve or turn
  down. Administrator mode: one administrator decides alone; separated mode (the forecast approval setting): the
  proposer cannot approve (enforced in the store, 403).

Accept, as tested (`auto_ontology/server/metrics/tests/`, 37 tests):

- *For every registered metric, the compiled SQL returns the same value as the tile that shows it (a test per
  organisation)*: `test_live.py::test_compiled_metric_equals_the_card_that_shows_it`, both organisations, this period
  and the previous one, unfiltered and with a filter (bank: region, product; energy: division). Checked before the
  cards were switched as well (all equal).
- *Chat's definition of revenue names the same table as the dashboard*: `test_chat_defines_revenue_by_the_table_the_dashboard_reads`
  (`erp_finance.revenue_allocation_monthly` in the chat answer and in the Executive card's sources; no
  `commercial_invoice`).
- *A changed definition is not used until approved, and the previous version stays readable*: `test_registry.py`
  versions tests in a throw-away database (draft unused by the compiler and the gate; approval puts it in force; the
  replaced version is `retired` and readable; separated mode refuses the proposer; the gate follows the approved
  version).

**The revenue conflict — waiting on the owner (not picked silently).** Energy revenue is defined two ways:

| Source | Definition |
|---|---|
| Glossary `demo_meta.metric_definition` (certified, version 1, owner Hala Nasser) | `SUM(erp_finance.commercial_invoice.amount_usd)` |
| Executive dashboard, verification gate, measure file | `SUM(erp_finance.revenue_allocation_monthly.allocated_revenue_usd)` |

Proposed choice (in force on this branch, shown with the conflict on Admin → Data → Metrics): **revenue = the monthly
revenue allocation**, as the product owner decided on 9 Nov 2026 (recorded in the measure file then); invoices are
registered separately as `invoiced_amount`. For the period checked the two differ by one cent (340,367,987.14 against
340,367,987.15). To decide: confirm, and then either correct the glossary row in the demo generator
(`dev_tools/gen_azirra_energy.py`, `METRICS`) or keep the conflict visible. Other findings of the same report, for the
owner: the Commercial card "Gas revenue" is tagged `revenue` but sums sales-gas invoices; "Margin rate" and
"Recordable injuries" carry a neighbouring metric's tag; "Unplanned shut-in days" is tagged `unplanned_downtime` but
counts well-days. The Executive card "Revenue" said "allocated invoice revenue"; it now says "monthly revenue
allocation".

Spec details that did not hold:

- `modules/*/data/contract.yaml` did not cover two existing measures: the bank's `credit_limit` (on
  `public.account`) and the energy company's `procurement_spend` (`amount_usd`). The contracts and bindings gained an
  `account` entity and the `amount_usd` column (additive).
- There was no approval-mode setting for definitions; the forecast approval mode (`predict.governance.approval_mode`)
  is reused rather than adding a second one.
- Pipeline loss and unplanned downtime cannot take the division filter (two-step join, or a location that is a field or
  a facility); their cards stay hand-written and their registered metric is organisation-wide.
- `docs/openapi/backend.json` was already far behind the code at the branch point; regenerating it for the new routes
  also brought in every earlier route change (generated output).

Left open: the KPI cards not listed above (they read figures that are not registered metrics yet); LTIF ships as a
draft (not in the organisation's glossary) and waits for approval; the Admin screen was built and type-checked but
not seen in the running app (the running stack is built from the main checkout and was not rebuilt from this branch).

## 1.1 Decide "data question" from the organisation's own vocabulary (D1, H4)

What was built:

- **`harness/vocabulary.py`**: per organisation, cached with its catalogue version (and ten minutes), the phrases
  that name its data — every registered metric's name, id and synonyms (English, Dutch, French, Arabic; drafts
  included), the dimension names; its modules' contract entities and column phrases; from its own databases' catalogue
  the business terms with synonyms, column attributes, table and column phrases; and the distinct values of the
  registered metrics' dimensions (field names, products, regions, sectors, countries, divisions, counterparties …),
  read through the binding, capped at 300 per dimension. Today: 706 phrases for Azirra, 142 for Sahra Gulf Bank.
- **`harness/intent.py`**: a message is a data question when it names a vocabulary phrase together with a question
  form, a period, a comparison, an aggregation word or a split by one of the organisation's dimensions. The existing
  rules stay (generic aggregation and list cues, generic finance measures with a value cue, now also with a
  comparison inside a question: "Why did ECL increase?", not "costs may rise next year"). The word list only says no for clear negatives: document cues (still first, now also French and
  Arabic), explanations without a period ("how is X calculated" added), and questions about the app or the
  assistant. Unicode is normalised first (case, accents, Arabic hamza forms, ta marbuta, alef maqsura, tatweel,
  Arabic-Indic digits); Arabic words lose their attached conjunction, preposition and article before matching.
- Follow-ups ("why?", "compare …", "and per month?", "et par mois ?", "ولماذا؟", "وماذا عن …") reach SQL right after a
  data answer in the same conversation, as before, now in four languages.
- The three places that classify a message use the same vocabulary: the chat route's decision
  (`chat/sql_turn.decide`), the gateway's chat turn (`identity.chat_turn_context`, so the turn records the same
  decision) and document search (`chat/documents.document_answer`). ADR-14 is unchanged: only the person's own chat
  message is classified, in code, before any model runs.

Accept, as tested (`harness/tests/test_intent_vocabulary.py`):

- Fixture of 40 questions per organisation (20 data, 20 not), with the four refused on 11 Nov ("What was oil
  production last month?", "Why did ECL increase?", "production by field in Q3", "LTIF this year") and five Arabic data
  questions (plus four Arabic non-data ones) each: **40 of 40** for both organisations, with the vocabulary from the
  shipped definitions alone and with the full vocabulary (catalogue and dimension values). The bar is 38.
- The 23 questions of the 9 November non-SQL browser test (the 22 and the one typed after them) get no SQL, with
  either vocabulary; so do the earlier non-data cases of `test_chat_sql_rule.py`.
- All existing ADR-14 tests pass (`test_chat_sql_rule.py`, `test_invocation.py`, `test_chat_entry.py`,
  `test_text_sql_outside_chat.py`).

Spec details that did not hold:

- The "22-question non-SQL test from 9 November" is a local browser spec (`zz-chat-nondata.local.spec.ts` in the session
  notes), not part of any suite. Its 23 questions are now a classifier test in the backend suite; the browser run
  itself was not repeated (it needs the app built from this branch).
- Table and column names make poor single words: the energy warehouse has columns that bring in "weather", "mean",
  "policy", "schema", and with them "What will the weather be in Abu Dhabi tomorrow" (the question that leaked SQL on
  9 Nov) became a data question. Table and column names now give multi-word phrases only; single words come from
  metric names and synonyms, contract entities, terms, attributes and dimension values, with a stoplist.
- SQL attributes have no link to a database (Phase 0 left them shared), so they are not part of any organisation's
  vocabulary; column attributes and terms linked to the organisation's tables are.

Left open: Arabic broken plurals are covered only by the synonyms written in the metric files (no stemmer); the
document search's embedding model is still English-only (the other half of H4, spec 2.3); the vocabulary is not shown
anywhere in the UI.

## 1.3 Check every chat answer strictly and show the result (D3, D4, D5)

What was built:

- **Strict check of the written answer** (`retrieval/text_to_sql/answer_from_rows.py`): the digit-set check is gone.
  The answer is checked by the tile analyses' figure check (`server/grounding.py`: sign, unit, scale, digits) against
  evidence built from the typed result rows — the formatted facts, every raw number with its unit and, for a change
  column, its direction — plus only the *dates and periods* of the question (its other numbers are no evidence any
  more). The model is asked once more naming the figures; a sentence whose figure still fails is removed (as tile
  analyses do); with nothing left the caller keeps its own description, never the wrong figure.
- **Units** (D5): a result column that is a registered metric (`SUM` of the metric's authoritative column, or
  `COUNT(*)` of its table, read from the executed SQL) takes the metric's unit and currency; otherwise the column's
  name says it — a currency code (`_aed` → AED), a count (count words win over money words: `invoice_count` is 17,
  not $17.00), a share, a change of a share in **pp**, a physical unit. Money without a known currency is written
  without a symbol (`amount_local` → 1.25M); `$` is only USD. The table under the answer
  (`frontend/lib/chat/formatValue.ts`) follows the same rules.
- **The label** (`server/chat/answer_check.py`, called from the chat route when the answer is final): for each result
  column that is a registered metric, on a row whose month is known (a period column in the row, or the query's
  condition on it), the server reads the figure again from the authoritative table — a statement it compiles itself,
  through `data.sql_read` in the person's own open data turn — and puts the figure *as the answer writes it* (value,
  scale, decimals, currency, month, organisation) to `finance.verify`. The answer carries **"Checked against the
  data"** when every figure is verified, **"Partly checked"** with the verified figures (and the others named), or
  nothing. Each checked figure carries metric, metric version, source table and period; in the chat a hover on it
  shows them (`MessageBubble.tsx`, `lib/chat/answerCheck.ts`).
- The label travels in the stored answer as a fenced block (like the chart fences); the chat shows it as a label and
  strips it for display, read-aloud, copy and tasks; exports and the agent's conversation history strip it as well.

Accept, as tested (`server/chat/tests/test_answer_check.py`, `frontend/lib/chat/formatValue.test.ts`):

- The four wrong examples of the 9 November review — direction ("Revenue fell 10.3%" when it rose), unit ("$4.2M" for
  4.2%), scale ("$12.35B" for $12.35M), digits ("1,234,999" for 1,234,567) — are refused in a chat answer (asked
  again, then removed); a mixed answer keeps only its right sentence.
- `amount_local` and `credit_limit_aed` are not written with `$` (backend and table); a count of invoices is a count.
- A registered-metric answer shows the checked label with metric, version, source table and period; changing the
  stored figure in the test's own table makes the label disappear; a second unchecked figure makes it "Partly
  checked"; the wrong currency, a figure without currency, or a row with no month gives no label.

Spec details that did not hold:

- "Run `finance.verify`" needs evidence the gateway produced in the same run; the chat agent's own query does not run
  through the gateway yet (spec 2.1). The label therefore re-reads the metric's figure through `data.sql_read` in the
  person's open data turn (compiled by the server from the registry, not written by a model) and verifies the answer's
  figure against that. Without the harness flag (no gateway turn) no label is shown.
- `agents/response.py` did not see the executed SQL or the organisation; the answer writer now gets the SQL, and the
  chat worker sets the organisation for the run (like the model pick).
- "A hover on a figure" inside the rendered markdown would mean rewriting the markdown renderer; the hover is on the
  figures listed in the label.

Left open: figures that are sums over several months, ratios and derived metrics are not verified (the gate's
formulas cover a few KPIs only); dashboard tiles do not show the label; the label was not seen in the running app
(the stack runs the main checkout).

### Merged in: the count-column fix of the base branch (99024d9f)

`feat/harness-sidekick-rag-d0` gained `99024d9f` after this branch was cut (a count is a number whatever is
counted; `test_count_columns.py`, `formatValue.test.ts`). It is merged in, not redone. In both formatters this
branch's version is kept: it already writes counts as numbers (the same names), and takes units from the registry.
Its count cases pass unchanged. Its "money stays money" cases expected `$` for names that name no currency
(`invoice_amount`, `invoice_total`, `avg_invoice`, `stage_2_exposure`, `accounts_balance`); under spec 1.3 they
are written without a symbol (`17.00`, `1.50K`), and a new case shows a registered metric's sum getting its
currency (`$17.00`). Names with a currency code (`invoices_usd`, `discount_usd`) keep `$` as before.
After the merge: backend suite 3591 passed, 141 skipped, 0 failed; frontend tsc clean, eslint 0 errors, vitest 13
passed.

## Final state of the branch

Commits: `2084c066` (advisory-lock test), `a56368ad` (1.2), `db3d131d` (1.1), `d0d8782d` (1.3), then the merge of
`feat/harness-sidekick-rag-d0` (count-column fix).

- Backend suite on the branch head, against the migrated copy `p1_suite`: **3570 passed, 141 skipped, 0 failed**
  (run in five chunks because the Docker VM ran out of memory during parallel image builds of another session; a
  chunk killed by the OOM killer was rerun). Commits 1.2 and 1.1 were each also run in a separate checkout of that
  commit: 0 failures (1.1 after one fix folded into its commit: a remark like "costs may rise next year" is no data
  question).
- Frontend: `npx tsc --noEmit` clean; `npx eslint .` 0 errors (one warning, `common/UserMenu.tsx`, from before this
  branch); `npx vitest run` 12 passed.
- Not done: nothing was checked in the running app (desktop and 375 px), because the running stack is built from the
  main checkout and must not be rebuilt from this branch; the store database of the running app is not migrated
  (`alembic upgrade head` adds the two registry tables; until then the shipped definitions are in force).

For the owner to decide: the revenue definition (section 1.2), LTIF as a draft metric, and the dashboard cards whose
metric tags point at a neighbouring metric.
