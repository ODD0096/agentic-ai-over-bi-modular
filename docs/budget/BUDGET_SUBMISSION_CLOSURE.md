# Budget Development & Submission — closure (Step 07)

Branch `feat/pp-budget` (from `feat/pp-w01`), 13 Nov 2026. Contract: [BUDGET_SUBMISSION_CONTRACT.md](BUDGET_SUBMISSION_CONTRACT.md).
Evidence: [BUDGET_SUBMISSION_TEST_REPORT.md](BUDGET_SUBMISSION_TEST_REPORT.md). Status words: **DONE** (code + a test
that ran green here), **PARTIAL** (built, a stated part missing), **NOT BUILT**. Nothing below is a release sign-off:
the spec's §16.4 Definition of Done (100-case matrix, reviewer-signed execution report, browser review) is not met.

## Slices (P0)

| Slice | Status | Evidence |
|---|---|---|
| Submission store, service, API, Next relay | DONE | `budget/{store,service,router}.py`, `frontend/app/api/budget/[[...path]]/route.ts`; flow + security tests |
| Cycle opened only on an approved target set; one owner task per unit from the approved allocation | DONE | `open_cycle`; BD-001 (wizard blocker + 423), happy path (5 tasks to the 5 ERP owners, replay idempotent) |
| Owner revisions: atomic batches, exact spread, CAS (428/409), idempotency, sign/period/account/cost-centre checks, 12-month completeness | DONE | `test_bd015_bd030_…`, `test_bd019_bd021_…`, `test_bd033_bd035_…` |
| Independent FP&A review (accept / return / request evidence), return → new revision, old readable | DONE | happy path; `test_bd056_bd067_…`; owner/controller self-review 403 |
| Typed per-unit exceptions, Head decides, never own, never hard reasons, no replacement amount, expiry | DONE | happy path (waiver), `test_bd056_bd067_…` |
| G2 completion manifest (exact set equality, zero never passes), G2 gate bound to the manifest hash | DONE | `test_bd009_bd056_bd063_…`, happy path, stale-after-freeze 409 |
| G3 calculation on exactly the G2-accepted candidate; tie-outs, reconciliation, engine parity; G3 bound to the run hash | DONE | happy path; `test_bd042_bd043_…` |
| Budget-bound balance sheet / cash flow (statements engine on the exact budget) | NOT BUILT | No published `BudgetDriverMapping`; the run says `UNVERIFIABLE`, never `VERIFIED`; hard FAIL under `FF_BUDGET_REQUIRE_THREE_STATEMENTS=1` (`test_bd070_bd079_…`, which also proves the working forecast is never read) |
| Process template + wizard + setup | DONE | `PP_budget_submissions_fy.yaml` (W01S), `projects/setup.py`; happy path asserts the five stages |
| Task Cockpit cards (unit task → Budget Editor, analyst steps → cycle, G2/G3 approval card) | DONE (code), not browser-reviewed | `BudgetPanel.tsx`, `WorkFocus.tsx`; tsc/eslint/prettier clean |
| Widgets PLAN-05 / PLAN-08 / PLAN-09 / CTRL-04 + inspector | DONE | registry contract tests; happy-path widget asserts (same figures as the run, unverified ≠ passed); unit-only reader denied |
| Agent prompts as drafts, read/propose policy, no Text-to-SQL | DONE | `test_http_contract_widgets_and_agents` |
| Security / regression | DONE (see report) | |

## Decisions taken here (no questions asked, per the owner)

1. **Template key `W01S`** for the new project type (the wizard's catalog is keyed by template key; `W01` stays the
   target-setting process). Steps: `open`, `collect` (+ system checks), `g2`, `calculate` (+ system checks), `g3`.
2. **The cycle is opened by the analyst** in the project ("Open the budget cycle") instead of an automatic G1 trigger:
   the owner decided budget submissions are their own process started after G1; the wizard refuses to create it
   without an approved target set and the API answers 423.
3. **Approved target set = the newest `APPROVED_FOR_BUDGET_SUBMISSIONS` revision for the FY** whose content still
   matches its hash; pinned by revision id and hash in the cycle; a later approved revision makes the cycle's target
   check fail (stale), never rewrites it.
4. **Unit owner = the ERP `owner_email`** resolved to a member holding `budget_owner` with the unit in scope. Qarnet:
   Saeed (Upstream), Mariam (Midstream & Gas), Rashid (Refining), Layla (Marketing & Trading), Omar (Corporate).
5. **Omar is both Corporate owner and the only financial controller.** Spec BD-084 makes the independence of a
   controller who submitted a unit policy-dependent: default it is an acknowledged qualification
   (`controller_prepared_unit`); `FF_BUDGET_G3_STRICT_INDEPENDENCE=1` makes it a hard 403. Reviewing or deciding G2
   always blocks G3.
6. **Statements policy off by default** (`FF_BUDGET_REQUIRE_THREE_STATEMENTS=0`), same pattern as Step 06's financial
   validation: G3 confirms P&L/reconciliation/tie-outs with the unverified statements acknowledged; on → G3 fails
   closed until a budget-to-driver mapping exists.
7. **Unit budget lines** = revenue, cost of sales, personnel, other operating costs, depreciation; interest and tax are
   group lines. Signs enforced on input. CAPEX targets are shown, not compared (no CAPEX schedule collected).
8. **Exceptions** are decided by the Head in the budget service (ledger event + decision row), not as a separate Work
   decision record; G2 itself is the Work decision that accepts them, with `waived_units` acknowledged.
9. **Approval steps carry no step-level gate** (a step gate would block a send-back after a change); the module's
   decision guard re-derives the candidate for approving routes, and the post-gate review re-runs all hard controls.

## Not built (follow-ups)

* Budget-bound three-statement run and `BudgetDriverMapping` (spec §5.6, BD-072…078); workforce/CAPEX sub-plans
  (§5.4.6–7, BD-052/053); FX/intercompany eliminations (BD-044/045); price/volume/mix narrative.
* Owner reassignment as a versioned act (BD-031); reminders/due dates on unit tasks; Excel import/export (§7.6,
  BD-095/096); `/history` and `/exports` endpoints as separate routes (history is inside the submission view).
* AI prework at runtime (no model runs; prompts are drafts), prompt evaluations (BD-086/087/091), cached briefs.
* Legacy screen migration M0–M7 (BudgetTab/PlanningDashboard retirement, deep-link redirects, BD-097…099).
* G4 challenge, G5 approval, G6 publication (Step 08). `fpa_submission` compatibility projection.
* Browser review of the new screens (desktop + 375 px) — not done here (no dev server by instruction).
