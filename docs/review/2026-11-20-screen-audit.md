# Screen audit — AI Finance Cockpit on localhost:3000 (20 Nov 2026)

Every screen captured on :3000 (18 user screens as the Corvane CFO, 37 admin/settings screens as the Corvane
administrator), each reviewed against an online benchmark of FP&A products (Anaplan, Pigment, Planful, Workday
Adaptive, OneStream, Board, Vena, Jedox, Datarails, Cube, Abacum, Oracle EPM, SAP, Microsoft Copilot for Finance) and
governance guidance (COSO GenAI controls Feb 2026, EU AI Act Art. 4 and 14, Gartner, McKinsey). The benchmark is at the
end. Only what the captures show is reported.

## Top priorities across the app

1. **Fix the broken screens:** Accounts and invitations (500, loops back to People) and Single sign-on (500s).
2. **Context on every figure:** unit, period, comparison basis, version and status (LE-10 working vs LE-09
   published), close status and data freshness (October shown as final while its close is Blocked).
3. **One truth per figure:** next-year EBITDA appears as 18,403 / 18,097 / 18,131 / 18,358; production as
   424.3 / 423.9 / 430.4 / 436.0; operating cash flow ≈ EBITDA although tax is 4,476; benchmarks disagree with the
   statements; Home says an item waits for CFO sign-off that Work shows as done.
4. **Finance completeness:** Financial Statements without budget/PY/forecast columns, no balance sheet, cash, net debt
   or covenant headroom; scenarios do not flow to capex/cash; no AFE register or funds check; no price/volume/mix/FX
   variance split; no close calendar/reconciliations.
5. **Approvals as one object, acted on in place:** amount vs DOA limit, requester, approve/reject with a reason; the
   same request now appears up to 6 times (Home ×4, Work, Workspaces, Budget Control, Data).
6. **AI governance hub:** inventory of agents/tools/prompts with owner, risk class, inherited permissions, per-agent
   kill switch and a global stop; a searchable log of agent runs (who asked, tools, figures, grounding, accepted or
   rejected with reason); data-use statement; AI-literacy help; hallucination flag on answers.
7. **Control gaps:** metrics changed by one administrator, model developer = approver, Work policies default
   "Prepare automatically", PII detection off, unnamed metric owners, custom prompt prefixes outside the Prompts registry.
8. **Navigation and names:** labelled sidebar; resolve Work / Agent tasks / Task Cockpit, Workspaces / Spaces,
   Catalog / All Data, People / Accounts / Work roles; regroup the 11-item admin top group; remove internal IDs and
   jargon (W8, fpa_store.…, AutoGluon, Sonnet 5.5 · Medium) from business screens.
9. **IBCS discipline:** favourable/unfavourable by meaning (not by sign), AC/BU/FC notation, no truncated axes or titles,
   filters and period toggles only where they do something.
10. **Empty areas:** Automations (0 schedules though the morning brief runs daily), Daily data feed, Zones, Spaces;
    Exports only as PPTX (no PDF/Excel, no as-of or approval status).


# User-screen review: AI Finance Cockpit (CFO seat, Corvane Energy Group)

Screens reviewed: home, chat, work, projects (Workspaces), spaces, spaces?tab=exports, automations, data (Catalog), exploration. No console or 5xx errors were captured on any of them. The "-full" captures match the viewport captures, because each page scrolls inside its own panels. Anything below a panel's fold is marked "not visible".

## Home (/home)
**Purpose:** a CFO morning cockpit with four columns: decisions waiting, morning brief, AI insights, and workspaces with tasks. The purpose is clear and the content is broadly coherent.
- **High.** Home contradicts Work. Home says "An agent is preparing an item for you · CFO sign-off", but Work shows "Agent preparing 0" and "CFO sign-off · FY27 targets & price deck" under Done. The Workspaces card for FY27 also shows "CFO sign-off" as a step not yet reached.
- **High.** Figures have no units or basis. Examples: "Upstream production is 424.3 against a plan of 436.0" (kboe/d? which period?), "Opex is 7,082, against 6,744 a year ago" (USD m? YTD?), "a contingency balance of 82", and "holds 91.2 in POs and 50.8 in open PRs". A CFO cannot act on these. (#3, #20)
- **Medium.** The brief is dated "Nov 20, 2026" but says "data as of Oct 31, 2026". The 20-day gap is not explained, and it is not clear that October is closed.
- **Medium.** The first AI Insight card is a broken state. It reads "Performance & Variance / No field values shown / Lifting cost per field", which is an empty widget in the most prominent insight slot.
- **Medium.** The card title "Opex and capex position" sits over a sentence that only covers opex.
- **Medium.** The decision card is good. It shows facts verified ("8 of 9 facts verified"), a red "not in its sources" flag, Options with "Recommended", and "Send back to FP&A" (#1, #3). However, no field for a reason is visible, and "Recommended" is placed on "Send back" with no rationale above the fold. "Edit the prompt" is a builder control and does not belong in front of a CFO.
- **Low.** The "Prioritization" column holds one tile, with a large dot-matrix "2", and leaves the rest of the column empty. The same two approvals appear four times on the page: in the tile, in Needs your attention, on the decision card, and in Tasks.
- **Missing.** The insights carry no risk grading (High/Med/Low) (#7) and no top-variance list with a driver split (#6). There is no entity or period context: the company name and the closing period never appear.

## Chat (/chat)
**Purpose:** "Ask your planning data" with the Chief of Staff and specialist agents. The purpose is clear and the suggested prompts are strong and specific to the domain.
- **Medium.** The three top cards are labelled "LOW", with no legend saying what is low. Their content is plain year-on-year KPI facts ("EBITDA is 15,008 USD m, 3.8% above…"), not insights.
- **Medium.** The model controls "Sonnet 5.5 · Medium", "Visuals · Standard" and "Tools · Auto" are engineering jargon shown to a CFO.
- **Medium.** The Agents section is cut off behind the composer at 1440x900, and the agent cards overlap the input bar.
- **Low.** The cartoon mascot in Gulf dress is a cultural-caricature risk for a Gulf group client. "80% band" is used without explaining it.
- **Missing / not visible.** No routing to agents is visible (#10). There is no answer-feedback control (#19), no statement of capabilities, limits or data use (#17, #18), and no visible label saying "agents propose, you decide".

## Work (/work), titled "Agent tasks"
**Purpose:** one inbox for everything assigned to me or my roles. The kanban columns (Agent preparing / Needs you / Waiting / Done) are clear.
- **Medium.** The title "Agent tasks" does not match the content: the cards are human approvals. The navigation calls this page Work, and there is also a "Task Cockpit" button whose purpose is not explained.
- **Medium.** A Done card still shows "Urgent" and "Due 22 Nov 2026". Urgency should clear once a card is done.
- **Medium.** The cards do not show the amount against the approval limit, the requester, or an approve/reject control with a reason (#1, #2). Card titles repeat the same long prefix: "CFO approval above 10 M · …".
- **Low.** The filter "Any AI readiness" is jargon. The assignee avatar reads "AV" while the user avatar reads "A".
- **Low.** "Export ready" is filed as a task in Needs you. It is a notification, not a task.

## Workspaces (/projects)
**Purpose:** collaborative process instances, each with stages, owners and progress. The stage-rail design works.
- **High.** Internal identifiers leak into the descriptions: "(W8 and fpa_store.budget_change_request)" and "(warehouse workflows W1, W2, W6)".
- **Medium.** The stage order is odd. In "Budget changes under the DOA", the step "Is the amount within the FP&A Manager's authority? · System" comes after "FP&A Manager review". The DOA check should route the request, not follow the review.
- **Medium.** "33% complete" and "50% complete" do not say what they are a percentage of. The workspace status is "Active", but the "At risk 0" counter shows no criteria.
- **Low.** The breadcrumb says "Work", but the sidebar gives this page its own icon. "Start a process" here, "Start a workflow" on Home and "+ New workspace" overlap.
- **Missing.** Period locks and approval gates are not visible on the cards (#2). Linked artefacts (scenario, forecast version) are not shown, so the boundary with the dashboards is not visible.

## Spaces (/spaces) and Exports
**Purpose:** a personal or shared canvas for saved chat answers, plus a list of exports.
- **Medium.** "Spaces" next to "Workspaces" is confusing naming, and both pages promise to "write together".
- **Medium.** The page is effectively empty: "My canvas 0 pages · only you" and Mentions with only its helper text. The "New space" button looks disabled beside a "New shared space…" input, and neither has guidance.
- **Medium.** The Exports tab sits inside Spaces, an unexpected place. The one row, "Executive-Overview-YTD-2026-11-19 · Dashboard deck · 214 KB · 17h", lacks the data as-of date, the author, approval status and version. "17h" is ambiguous.
- **Missing.** Only PPTX is offered; there is no PDF or Excel (#15). There is no sign that the deck was reviewed before distribution (#1).

## Automations (/automations)
**Purpose:** scheduled reports and threshold alerts, each approved before delivery. The purpose statement is good.
- **High.** The page is completely empty: 0 schedules, 0 triggers, 0 approvals, and "Nothing here." Yet Home shows a daily Morning brief, which is plainly an automation and is not listed. There are no templates or suggestions either, such as a month-end variance pack or a covenant or budget-threshold alert (#11, #7).
- **Medium.** The banner reads "Email is not available, because the mail plugins are connected read-only". That is an implementation detail shown as a user message, in a warning colour.
- **Low.** The counts are shown twice: in the header pills and again in the sub-tabs.
- **Not visible.** The contents of the Audit log tab (#4).

## Catalog (/data), titled "All Data"
**Purpose:** browse the source databases and the reference documents.
- **Medium.** The navigation says Catalog, but the page title is "All Data". Database names are raw snake_case (corvane_erp_finance…) with no business description.
- **High (for FP&A trust).** No freshness, last load, owner, row counts or data-quality status is shown. Reliable data is the top FP&A pain point, so the catalog should show trust indicators (#3, #14). Source systems and connectors (ERP, procurement, historian) are not named as such.
- **Low.** The sentence "the documents of your repositories follow it" is unclear. All 27 documents are "active" peer filings. Q3 interims are dated 2026-09-28, before the quarter ends, which is implausible. No internal documents appear, such as budget memos or the DOA policy.

## Ontology explorer (/exploration), titled "Exploration"
**Purpose:** a graph of the semantic objects behind the data.
- **Medium.** At 150% zoom the graph is dense and cropped: nodes are cut off at the edges ("roduction Monthly", "Free Cas…", "Market Drivers I…") and labels overlap.
- **Medium.** The legend uses technical vocabulary: "Column Attribute", "SQL Attribute", "Custom Analysis", "Terms 61". A red dot next to the database selector is unexplained. Some nodes carry a "(Corvane)" suffix and others do not.
- **Missing.** There is no path from a KPI on a dashboard to its source objects (#3). For a CFO the page has little value without that lineage entry point; it reads as an admin or analyst tool.

## Cross-screen
**Navigation and naming.** The sidebar is icons only, and no labels or tooltips are visible. Names collide: Work / "Agent tasks" / "Task Cockpit"; Workspaces / Spaces; Catalog / "All Data"; Exploration / Ontology explorer; process / workflow / workspace. No screen shows the company (Corvane), the entity or the plan version and period, though a CFO needs that context everywhere. An unexplained orange-pink bar appears on the right edge of every screen.

**Overlaps.** The same two USD 18 m and USD 12 m approvals appear on Home (four times), on Work, and as open tasks under Workspaces. They should be one object with one action surface. Spaces overlaps both Workspaces (collaboration) and Chat (the Canvas button). Exports belong with Work or Dashboards, not in Spaces.

**The 5 most valuable improvements**
1. **Units, period and basis on every figure.** Show the period, unit and comparison basis (e.g. "USD m, YTD Oct, vs BU"), plus a visible entity/version/as-of strip in the header (#3, #20). Fixes the High items on Home.
2. **One approval object, actioned in place.** On Home and Work, show the amount against the DOA limit and the requester, with Approve / Reject / Send back and a mandatory reason. Drop the duplicate tiles (#1, #2).
3. **Make the screens consistent and fix broken states.** Reconcile agent status and stage status across Home, Work and Workspaces (the CFO sign-off contradiction). Remove "No field values shown" and other empty insight cards.
4. **Rename and merge the overlapping pages.** Use plain terms (Approvals & tasks, Processes, Notes/Canvas, Data sources). Fold Spaces/Exports into those, label the sidebar, and remove internal ids and jargon ("fpa_store…", "AI readiness", model pickers, "mail plugins").
5. **Fill Automations and give Catalog trust indicators.** List the morning brief as an automation, and offer templates for a month-end variance pack and budget/threshold alerts (#11, #7). In Catalog, show freshness, owner and quality per source, and link KPIs to their lineage in the explorer (#3, #14).

# FP&A dashboards review — Corvane Energy Group (CFO view)

Scope: All dashboards + 8 FP&A dashboards. Viewport and full captures show the same content; each page fits one screen, and longer lists scroll inside their tiles. No console errors on any page. Benchmark items are cited as [#n].

## All dashboards (overview)
**Question:** which dashboard do I open? The eight cards each state a question with three KPIs. That works well.
- **Med:** no units and no period on the cards ("15,008", "Brent 83.8", "Last successful load 0.4" without "days ago", "Actual vs budget, last month 11").
- **Med:** truncated text: "20 budget codes · incl. a…", "vs October estimate at 1…", "80% spent · 83% of year…".
- **Low:** on the Forecast card, "+0.1% vs forecast" sits under "EBITDA forecast" (forecast vs forecast). The page itself says "vs October estimate".

## Executive Overview
**Question:** where does the year land vs budget, and what needs a decision? It is mostly answered: the KPI strip, the three statements (Actual / FC FY / BU FY / Gap), the budget-to-forecast bridge (17,640 → 17,927) and the drivers all reconcile (+1,055 −762 −6 = +287; +1,088 −776 −6 −2 = +304).
- **High:** OCF YTD 14,964 is almost equal to EBITDA 15,008, although income tax is 4,476 (Statements). Tax does not appear to be deducted, so the cash figures are not credible.
- **High:** the "Balance sheet" shows working capital only. There is no cash, net debt, gearing or covenant headroom, which a CFO of an O&G group expects [#9].
- **High:** the Operational KPIs strip claims comparisons it does not show: "Brent vs price deck 83.8", "3-2-1 crack vs plan 7.2", "AFE spend vs plan 541" (no deck or plan values, and 541 equals Capex). Units like "Flaring 19.8 MMscf" have no period or target.
- **High:** the Oct actuals are shown as final while "Oct interval close" is Blocked (3 of 5). There is no preliminary/close-status or data-freshness flag.
- **Med:** "Performance by entity" heatmap: the basis (vs BU? PY?) is not stated. Colour seems to follow sign, not meaning: Upstream OPEX "−15.9%" is red and R&M CAPEX "+49.9%" is green, which contradicts [#20]. Row labels are cut ("Midstream &", "Refining & M"), and text on green cells is unreadable.
- **Med:** "Top variance drivers" has no period or basis label (it is YTD vs BU). "Risks and opportunities" shows "Volume impact −41.5" without a unit, and the event text is truncated.
- **Med:** the "Close cycle" tile lists an AFE supplement and a low-price case, which are not close steps. Its rows and status are clipped ("Blocke", "Oct…"). It duplicates the Cycle dashboard.
- **Med:** there is no management commentary or narrative with a named reviewer [#6], and no ask-for-decision list beyond "Change requests pending 4".
- **Low:** "EBITDA by month" uses a truncated axis (1,450–1,550) that exaggerates the swings, and the "+0.7%" chip is unexplained. Forecast and budget are both dashed, against IBCS [#20]. "Capex −25.3%" is red, which is ambiguous (an underspend may mean a delay).

## Financial Statements
**Question:** where does revenue go, and what is left as net income? The Sankey and the P&L answer it. The P&L reconciles (28,050 → 6,427).
- **High:** the dashboard named "Financial Statements" has no balance sheet or cash flow; those sit on Executive. The income statement shows Actual and % of revenue only, with no BU/PY/FC columns or Δ [#20].
- **High:** "Industry benchmarks" disagree with the company's own figures on the same page: revenue growth 2.5% vs the +3.7% KPI, gross margin 79.5% vs 78.8%, EBITDA margin 53.7% vs 53.5%, opex+G&A/revenue 25.8% vs 25.2% computed, capex/revenue 2.1% vs 1.9%. The period and peer basis are not stated.
- **Med:** plausibility: a gross margin of 78.8% and an EBITDA margin of 53.5% for an integrated group with refining and retail (crude purchases should dominate cost of sales). Capex/revenue is ~2% and D&A of 3,660 is about 6.8× YTD capex.
- **Med:** in "Against each peer, by quarter" it is unclear what the values are (a gap to Corvane? a raw metric?). The last row is cut ("Sabkhat Refining & Marketin…"). The selected chips ("All units", "Revenue growth") are white text on white and unreadable.

## Performance & Variance
**Question:** which variances matter, why, and are they explained? This is the best-answered page. The variance tree reconciles (+375 −84 +13 = +304; Upstream children sum to 375), the last-month bridge reconciles (1,471 → 1,482), and commentary carries status and owner [#6].
- **Med:** "Material variances 12" vs 13 commentary items listed (and Cycle shows 9+2+1+1 = 13). The materiality threshold is not shown.
- **Med:** the commentary period is unstated. The item net (~+14) matches last month (+11), while "USD 556 m gross" reads as a period figure. Accepted items show no reviewer or acceptance date [#1, #6].
- **Med:** the KPIs "11" and "304" have no sign, % or favourable/unfavourable marker.
- **Missing:** price/volume/mix and FX decomposition of the revenue variance (realised price vs deck, volumes, crack) [#6]; drill to transactions [best practice].

## Forecast & Outlook
**Question:** where does the year land, and does the model agree with finance's forecast? Only the first half is answered. The page never puts the ML forecast next to finance's LE for FY26.
- **High:** next-year EBITDA has four unreconciled figures. Forecasts table: 18,403 (Nov 26–Oct 27). Plan for the same months: 18,097. Scenarios: Working/Baseline FY27 18,131, with the model baseline at 18,358.
- **High:** which version is "17,927"? Cycle shows LE-10 as *working* (12 Nov) and LE-09 as published, and the KPI compares against "October estimate 17,918". Executive shows 17,927 as the FY forecast without a version or status.
- **Med:** there are two accuracy definitions: "Forecast accuracy 98.9%" (one month: 1,466 vs 1,482) and back-test values of 99.3–99.7%. Monthly EBITDA error below 1% is an over-claim, and there is no WAPE/bias trend [#8].
- **Med:** jargon: "Gradient boosting on past values", "AutoGluon ensemble +1.64 pt", "Best fit". The governance tile shows no approver or approval date for models.
- **Missing:** driver-based rolling forecast by segment with assumptions (price deck, volumes, cost inflation) [#8]; FY cash and net-debt landing.

## Scenario Planning
**Question:** which drivers moved, and what happens if they move further? The drivers, presets, P10/P90 range and model check exist.
- **High:** in the default state the table reads "0.00%" everywhere and "vs prior forecast —" is empty. The P&L variances panel renders greyed-out (light grey, low contrast) and looks disabled.
- **High:** scenarios flow to EBITDA and OCF only. Capex has "no driver moves it", and there is no balance sheet, net debt or covenant effect [#9]. There is no saved-scenario comparison, owner or status.
- **Med:** "Demo Gradient boosting with drivers model · not approved" is shown to the CFO, although Forecast states "a model not approved shows no forecast". The model check gap is +261 (18,097 vs 18,358).
- **Med:** the page header "1 Jan – 31 Oct 2026 vs … 2025" and the Month/YTD toggle are irrelevant to an FY27 what-if. The entity/region filters duplicate the in-tile chips.

## Budget Control
**Question:** which codes run out, and which requests need a decision? It is answered well: budget, actual, commitments and available reconcile (4,184 − 3,368 − 776 = 40), and run-out by code with AFE IDs is shown [#12].
- **High:** the budget scope is undefined. 4,184 matches neither the opex budget (7,560) nor the capex budget (869/724), and it is not stated whether it is FY or YTD.
- **Med:** contradiction: Field A infill wells is 66% spent / 68% complete (on track by earned value), yet the run-out projection shows "Over 103.3". A cost move *out* of an over-running code (1.4) is also odd.
- **Med:** "Change requests pending 4 / USD 38.2 m", but the lists show 3 (36.0) on Budget Control and Data. The contingency donut "57%" has no stated denominator.
- **Med:** the burn-down chart is cramped: the y-axis shows only 491 / 194 / −103, and x-axis labels are not visible. Titles are truncated ("Commitments by budg…", "Cost moves between pr…", "Year-end carryover cand…"), and so are request names ("Contingency for Field B we").
- **Missing:** an AFE register (approved AFE vs EAC, supplements, JV partner approval), funds check/reservation [#12], and commitments ageing.

## Cycle & Process Control
**Question:** which processes are blocked, and who acts? It is answered: blockers come with owner and reason, plus bottlenecks and ageing. Counts reconcile (bottlenecks 19 = open steps; ageing 4 = blocked).
- **Med:** "Overdue 7", but the due table shows step 2.3 (due 27 Oct) as "In progress", not overdue. "Close cycle time 19 days" for an unfinished close is elapsed time, not cycle time.
- **Med:** "AFE cycles" lists a contingency request and project design stages, which mixes AFEs with budget changes.
- **Missing:** a close calendar (working day N of M), reconciliation status, and JE approvals [#13].

## Data & Configuration
**Question:** did every source load, and what is not mapped? It is answered (freshness, success by source, mapping coverage; 12+3+1 = 16 unmapped) [best practice: data reliability].
- **Med:** the failed load (Production historian 96.8%) is not visible in "Integration health", which shows only 3 of 6 sources.
- **Med:** off-topic tiles: Change requests (third copy), Flagged postings (copy of Performance), Delegation of authority (Admin), AI acceptance rate.

## Cross-dashboard
- **Figures:** the YTD core figures reconcile well (EBITDA 15,008, revenue 28,050, opex 7,082, capex 541 everywhere). The inconsistencies are next-year EBITDA (18,403 / 18,358 / 18,131 / 18,097), production (424.3 / 423.9 / 430.4 / 436.0 kboe/d, with no period), benchmark ratios vs the statements, change-request counts (4 vs 3 shown), and material variances (12 vs 13).
- **Naming:** "Opex" = "Operating cost and G&A" (7,082) ≠ "Operating cost" (6,395) ≠ "Operating costs" (forecast). There are three version vocabularies: "Budget FY26 v4" / "Budget", "October estimate" / LE-09, and "Working forecast". Field names vary: "Field C (JV 35%)" vs "Field C operations (JV share)".
- **Layout:** the same header, filters and Month/YTD toggle appear on every page even where they do nothing. Many titles are truncated. Content scrolls inside tiles and is hidden from screenshot and export. The dot-matrix KPI font hurts legibility.
- **Duplication:** EBITDA by month ×3 (Exec, Performance, Forecast); change requests ×4; anomalies ×2; close cycle ×2; three statements on Exec rather than Statements.

## Six most valuable improvements
1. **Close status and data freshness on every finance page**, with figures marked preliminary while a close is open; the plan version and status on every forecast figure (LE-10 working vs LE-09 published) [#3, best practice]. *High*
2. **Complete and correct the statements:** move the three statements to Financial Statements with BU/PY/FC columns and Δ. Add cash, net debt and covenant headroom. Fix OCF so it is after tax. Keep Executive as a summary [#9, #20]. *High*
3. **One next-year EBITDA:** reconcile the forecast table, scenario baseline, plan and model check, and show the ML forecast vs finance LE side by side with WAPE/bias history [#8]. *High*
4. **IBCS discipline:** favourable/unfavourable by meaning (heatmap, capex), the basis stated on every comparison, AC/BU/FC notation, signs and units on every KPI, and no truncated axes or labels [#20]. *High*
5. **Variance decomposition** of revenue into price, volume, mix and FX, and of opex by driver. State the commentary period, with a named reviewer and acceptance date [#6, #1]. *Medium*
6. **Scenarios through the full model:** capex, cash and net debt, saved scenarios compared side by side with owner and status; no unapproved "Demo" model in front of the CFO; and an AFE register (AFE vs EAC, JV approvals) in Budget Control [#9, #12]. *Medium*

# Admin review: AI Finance Cockpit (Corvane, administrator)

All 37 `a_*.txt` captures were read, along with the viewport PNGs of the main screens. Only what is visible is reported.

## 1. Per screen (severity in brackets)

- **Overview**: usage counts and next steps. Says "Modules 1" while Modules lists 9. "Agent tasks 0" while agents ran 73 times in 30 days. No AI health shown (failed runs, ungrounded answers, cost). [M]
- **Modules**: turns features on, sets defaults and materiality thresholds. The same module is called "Budgeting & FP&A", "Planning & Performance" and "01 · Budgeting & Analysis". About 50 rows say "Catalogued / No agent yet", plus 7 deprecated modules: noise. [M]
- **FP&A settings**: a "Retired screen" stub that can still be reached. [L]
- **People**: business function per person. 7 of 8 people have no function and "see every dashboard", so access fails open. The audit trail is full of test entries ("Test: switch … off", repeated "comparison run…") and some actions are by an unnamed "an administrator". [M]
- **Dashboards and access**: mixes the organisation profile (type, sector, fiscal year) with access per dashboard. The function list repeats for every dashboard; a matrix would read better. [L]
- **Widgets**: governed registry; publishing needs a reason and a second administrator (good). Nearly every preview says "needs the permission fpa:read, which you do not have", so the administrator cannot see what they approve. Every widget shows "0 saved · 0 placed". [M]
- **AI Cockpit**: really configures the Home widget column, so the name misleads. "Forecast: Upstream production" is listed twice. Its job overlaps with Widgets. [M]
- **Morning brief**: the default prompt for the brief, with versions and a reason (good). The UI is just the raw prompt (jargon such as {organisation} and "evidence ids"). Belongs under Prompts. [L]
- **Feedback**: one item: "The Chief of Staff could not finish this answer". Work monitor meanwhile reports "Failed agent runs: None". No triage and no "hallucination" flag. [M]
- **Brand**: "Frontier yellow · In use" and "Indigo · stored choice (sets the default theme)" contradict each other. [L]
- **Design system**: a developer gallery of design tokens, not an administrator task. [L]
- **Daily data feed**: empty ("no daily feed for this kind of organisation yet"), yet "Run now" is offered. Says "Synthetic data" in the product. [M]
- **Agent Store**: agent cards with features, tools, runs and cost, a good start for an inventory. Avatars are themed cartoon figures. "0/0" is unexplained. No visible per-agent on/off, owner or risk class. Its Tools and Skills tabs duplicate the nav pages. [M]
- **Tools**: per-tool on/off, skill choice and the Chief of Staff capability gateway (SQL "only for your own chat question"). Strong, but long, and it overlaps with Agent Store → Tools. [L]
- **Skills**: built-in and own skills, with approval (sound). Labels use internal ids ("Budgeting fpa · budgeting", "Hse · insights"). [L]
- **Prompts**: versioned prompts with four-eyes on decision-critical ones (good). Many prompts show "Used by —" (orphans). Duplicates: "Optimization advisor" ×3, "Target advisor" and "Targets advisor". Prompts of modules that are off and a "Legacy overrides" tab are still listed. [M]
- **AI refresh**: list of regeneration runs. One run was "interrupted · 1 could not be written" with no detail and no retry. [L]
- **Processes**: versioned workflow templates; shows raw ids. [L]
- **Work roles**: strong segregation of duties: nobody changes their own roles, and an administrator decides only with a role granted by another administrator. The 20-role list repeats for every person. This is the third role concept, next to People functions and Accounts. [M]
- **Work policies**: agent mode per module. The default is "Prepare automatically", the least restrictive option, and the evidence baseline is "None". [M]
- **Work monitor**: hash-chained audit ledger ("chain is intact (180 events)"), incidents, failed runs. The best governance screen. It has no filter by agent or person. [L]
- **New predictions**: quality policy and lifecycle, with Quick help (good). "No version saved yet". "Signed in as admin · model developer". [M]
- **Predictive governance**: production models with WAPE and acceptance results. Every model is developed by the Platform Admin and approved by the same Platform Administrator: a segregation-of-duties failure. Its Widgets and People & audit tabs duplicate other screens. [M]
- **Sources and pipelines**: 6 connections, 6 runs, 83/83 checks passed (good). Overlaps with Connections. "57 of 86 certified" is not reconciled with "0 of n" shown per source. [L]
- **Data & AI Flow Explorer**: evidence-typed lineage (strong idea). It shows **0 source systems and 0 processing stages**, contradicting Data operations. "Orchestrator: not configured". It lists a "Management Reporting Agent" that is not in Agent Store. 8 of 9 modules have "no evidence yet". There is no freshness SLA. [H]
- **Metrics**: one definition per metric, conflicts shown openly. Every owner is "not named". The conflicts are shown as raw JSON. "One administrator may propose and approve a change" contradicts the two-administrator rule for widgets and prompts. [H]
- **Connections**: bare database names, with no status, owner or last sync. Legacy styling. Duplicates Sources. [M]
- **Zones**: empty, and the term is never explained. **Rules**: empty, and sends you to a "Discovery page" that is not in the nav. [M]
- **Tags**: only an auto-generated "PII" tag. Legacy page with no clear FP&A use. [L]
- **Sensitive data**: PII detection is **Off**, so ingest skips PII classification. [H]
- **Semantic input**: "Custom Prompts" are prefixes applied to *all* prompts. That bypasses the versioned, four-eyes Prompts registry. Empty Glossary that overlaps with Metrics. [H]
- **Semantic compilation**: a destructive "Reset Semantic Layer" button next to a toggle; no confirmation was visible in the capture. Jargon. [M]
- **Accounts and invitations** (`/settings/users`): redirects to `/admin/people` and shows only "Request failed (500)". 6 console errors: 500 on `/api/packs/admin` and `/api/me/profile` ×2. The org name is missing from the header. People tells you to go to "Access → Accounts and invitations", which sends you back: a loop. Accounts cannot be managed. **[H]**
- **Single sign-on**: 4 console errors (500 on `/api/me/profile` ×2). Org name missing. Bare OIDC form with no status, no test button and no role mapping. [H]
- **Assistant**: the nav says "Assistant", the page title says "Agent Settings". Only an SQL visualisation toggle and the query timeout; belongs under Tools → SQL engine. [L]
- **Import and export**: jargon ("Apache Ossie", "Regenerate Embeddings"). "Replace Existing Data" deletes data with no visible warning step. [M]

## 2. Information architecture

- **The top group (11 items) is a catch-all.** It mixes organisation setup, the Home experience, AI feedback, a developer tool and synthetic data. Proposed groups:
  - **Organisation**: Overview, Modules, Brand.
  - **People & access**: People, Accounts, Work roles, SSO, Dashboards and access.
  - **Experience**: Home widgets, Widget registry, Morning brief.
  - **AI governance**: Agents, Tools, Skills, Prompts, Work policies, AI refresh, Feedback, AI audit.
  - **Predictions**.
  - **Data**: Sources, Lineage, Metrics, Sensitive data, Semantic layer, Import/export.
  - **Developer**: Design system, Daily data feed.
- **Merge these:**
  - People, Accounts and Work roles into one person record with tabs (function, business roles, account).
  - Connections into Sources and pipelines.
  - Agent Store's Tools and Skills tabs into the Tools and Skills pages.
  - Semantic input's Custom prompts into Prompts, and its Glossary into Metrics.
  - Morning brief into Prompts.
  - Assistant into Tools.
  - The predictive Widgets and People & audit tabs should link out instead of duplicating.
- **Widgets vs AI Cockpit vs Dashboards and access:** these are three distinct jobs (registry, Home column, visibility), but the names hide that. Rename AI Cockpit to "Home widgets".
- **Predictive vs Metrics:** rightly separate (models vs definitions). Settings vs Admin: the `/settings/*` pages are an older style generation and should be brought in line.
- **Misplaced:**
  - Design system and Daily data feed are developer tools.
  - Zones, Tags and Rules are generic catalog features: empty, unexplained, and Rules is a dead end.
  - `/admin/fpa` is a leftover stub.
- **Unclear names:** AI Cockpit, Agent Store (nothing is bought), Assistant, Zones, Semantic input/compilation, Apache Ossie, Chief of Staff, and raw module ids (budgeting_fpa, Hse).

## 3. Governance gaps vs the benchmark

- **#1 Proposals: mostly present.**
  - Present: "Agents research and prepare proposals", tools tagged "proposes; a person decides", two-administrator widget publication, four-eyes on prompts.
  - Gaps: Work policies defaults to "Prepare automatically", and one administrator can propose *and* approve a metric.
- **#2 Inheriting permissions: partly.** The SQL engine runs only for the requester's chat turn, and previews respect permissions. No screen shows an agent's effective permissions or the period locks it respects.
- **#3 Lineage:** the Flow Explorer is empty at source and processing level, and dashboard use is not logged. Ungrounded answers are not surfaced anywhere in Admin.
- **#4 Audit log:** the Work monitor ledger is hash-chained, but there is no per-run log of agent queries and outputs (requester, tools, cited figures, grounding result, accepted or rejected). Tool use is counted "without any content". The People audit trail has test noise and anonymous actors.
- **#5 Kill switch:** fragmented across Tools, the capability gateway, Work policies "Off" and Modules. There is no visible per-agent off on Agent Store and no single "stop all AI" control.
- **COSO (inventory → assess → monitor):** there is no AI inventory or risk register for agents: no owner, risk class, intended use, human validation step or evidence retained. Model governance exists only for prediction models, and there the developer is the approver.
- **#17 Data use:** no statement was seen on provider, retention or training on customer data, nor on certifications. PII detection is Off.
- **#18 AI literacy (Art. 4/14(a)):** only Quick help on Predictions and "How to read this map". There is no capability or limits statement per agent and no user onboarding or acknowledgement.
- **#19 Feedback:** thumbs only, with no hallucination flag and no triage. A failed answer is missing from "Failed agent runs".
- **#14 Connectors and MCP:** database connections only. There is no API or MCP client registry and no read-only-by-default statement.

## 4. Six most valuable improvements

1. **Fix Accounts and invitations and SSO.** Repair the 500s on `/api/packs/admin` and `/api/me/profile`, end the People ↔ Accounts loop, and add SSO status and a test button.
2. **An AI governance hub.** List every agent, tool and prompt with owner, risk class, intended use, mode, inherited permissions and a per-agent kill switch, plus one global "stop all AI" (#2, #5, COSO).
3. **An agent run audit.** Make every run searchable: who asked, which tools, which figures cited with grounding result, accepted or rejected with reason. Link it from Feedback and Overview, and count failed and ungrounded answers (#3, #4, #19).
4. **Close the control gaps.**
   - Two administrators for metric changes, and model developer ≠ approver.
   - Work policies default to "Assist".
   - PII detection on.
   - Named metric owners.
   - Move Semantic-input "custom prompts" under the versioned Prompts registry.
5. **Regroup and rename the navigation** as in section 2. Merge People, Accounts and Work roles, and Connections with Sources. Move developer screens out, and hide or explain Zones, Tags and Rules.
6. **A data-use and AI-literacy page.** Cover provider, retention, no training on customer data, certifications, per-agent capabilities and limits, and user acknowledgement (#17, #18). Also make the Flow Explorer agree with Data operations: it reports 0 sources against 6 connections.

## Benchmark

Priority capabilities a reviewer should check (with who does it):
1. Agent actions are proposals a named person accepts/rejects with a reason (Abacum, Rillet, Anaplan, Board) — SOX evidence, EU AI Act Art.14(d).
2. Agents run with the requesting user's permissions, period locks and approval gates (OneStream, Board, Planful, Jedox, Anaplan).
3. Every figure traces to source (lineage, citations); ungrounded output flagged (Abacum, Planful, Jedox).
4. Immutable audit log of every agent query/run/output, who requested, what changed (OneStream, Abacum, Board, Jedox).
5. Per-agent kill switch and features on/off (Workday admin gating; AI Act Art.14(e) "stop").
6. Variance analysis: top variances / threshold breaches, decomposition by driving dimension, drafted commentary for a named reviewer (Workday Planning Agent, MS Copilot for Finance, Pigment Analyst, Oracle, Vena).
7. Proactive anomaly / insight feed with risk grading = morning brief (Planful Signals High/Med/Low, Oracle IPM Insights, Pigment, Anaplan Finance Analyst).
8. Driver-based rolling forecast with ML baseline and the method stated (Planful Projections ALGO, Jedox, Board Foresight, Anaplan Forecaster).
9. Scenarios that flow through P&L, cash flow and headcount together on the same objects as the dashboards (Abacum, Pigment, Board).
10. Orchestrator agent routing to specialists, routing visible to the user (Board Agent Orchestrator, Vena Copilot, SAP FP Assistant).
11. Scheduled/background agent workflows and saved recurring analyses (OneStream, Planful "Recipes") -> Automations.
12. Budget control: funds check & reservation; commitments/obligations/actuals vs funds available (Oracle budgetary control); AFEs separate from plan-vs-actual.
13. Close & consolidation support: reconciliations, JE drafts for approval (Pigment consolidation, Board Controller agent, MS reconciliation agent, Rillet, Campfire).
14. Openness: MCP/API inheriting permissions, read-only by default; connectors ERP/CRM/HRIS/data platforms (Planful, Jedox, Board, Vena, OneStream, Abacum).
15. Export board-ready PPT/PDF/Excel (Datarails, Workday, Pigment).
16. Work inside Teams/Slack/Excel (OneStream, Vena, Cube, Datarails).
17. Data-use transparency (no training on customer data) and certifications (SOC2, ISO27001, GDPR).
18. AI literacy in-product: help, onboarding, capability/limit statements (EU AI Act Art.4 since Feb 2025, Art.14(a)).
19. Feedback on answers (rate, flag hallucination) (Board).
20. IBCS-consistent notation: AC solid, PY grey, PL/BU outlined, FC hatched; ΔPY/ΔBU; favourable/unfavourable by meaning.

Dashboard best practice: two-tier KPI set (stable core + initiative KPIs), single source, metrics in context (benchmark, trend, variance), actionable, simple, drill-down, real-time variance alerts; unreliable data is FP&A's #1 tech pain (61%, AFP 2025 via Datarails).

Governance: COSO GenAI internal-control guidance (Feb 2026): govern -> inventory -> assess -> design -> implement -> monitor; risk-control matrix must describe the AI system, the human validation step, the evidence retained. McKinsey: human in the loop at critical risk/control points. Gartner: set governance early.
