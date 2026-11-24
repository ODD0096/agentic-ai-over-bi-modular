# Variance Engine — functional description

**Module:** Budgeting & FP&A · **Where you see it:** Dashboards → Performance & Variance (and its Variance Investigation),
Actuals & Variance, the WS4 Variance & Commentary workspace · **Owner:** FP&A

## 1. What it is for

The Variance Engine answers: *which differences between actual results and the plan matter, why did they happen, and
are they explained?* It compares actuals with the budget, the forecast and the prior year, from the group down to cost
centre, asset and GL account, splits a variance into its drivers (volume, price, cost) and tracks whether material
variances have accepted commentary. It is a review tool: it never posts to the ledger or approves anything.

## 2. The data it uses

| Data | Source | Notes |
|---|---|---|
| Actuals | General ledger lines of closed months | profit-signed: revenue positive, costs negative |
| Budget | The locked budget version of the fiscal year | per cost centre, account and month |
| Forecast | Forecast versions (latest estimates) | see §6: the comparison is the last approved forecast |
| Prior year | Ledger lines of the same months a year earlier | |
| Production | Monthly actual and planned volume per asset | in the asset's own unit: kboe/d (fields), kbbl/d (refineries), ML (retail) |
| Cost index | Monthly cost inflation index and its plan | for the cost-inflation driver |
| Commentary, flagged postings | The variance commentary and flagged-posting registers | carry an entity but no region |

## 3. What it calculates

**Variance** = actual − comparison (USD m). Positive is better for profit, because every line is profit-signed.

**Missing is not zero.** When the comparison has no figure, the tree says so instead of a number — never 0 and never
another comparison's figure: **"No forecast"** (or "No prior year", "No budget") when every line of the row lacks it,
**"Partial · 6 of 8 lines"** when only some lines have it (no partial figure is shown). In the Variance Investigation a
comparison the data does not provide is **"n/a"**. A real zero in the plan stays a 0.

**Scope.** Every figure follows the entity filter. Every figure whose source carries a region follows the region filter.
The commentary, flagged postings and AI acceptance have no region in their source: under a region filter they stay for
all regions, and every KPI and every item of those cards says **"· all regions"**.

**Periods.** *Month* = the last closed month. *YTD* = the closed months of the fiscal year; the budget of months not yet
closed is excluded. The cards follow the Month/YTD choice; the **Variance Investigation is always the last closed month**
and says so ("· last month"), so its lifting cost can differ from the period figure on the "Lifting cost per field" card.

**Driver bridge (period).** Budget → volume → price and margin → cost inflation → other Opex (unexplained) → cost of
sales → actual. Drivers are drawn green or red; the **unexplained** part — the gap left after the measured drivers —
is drawn **grey**, with the note *"Grey = unexplained: the gap left after the measured drivers"*. One word everywhere:
**unexplained** (the bridge, the investigation, the variance result, and what a reviewer marks in WS4). Price and
margin is the revenue gap after the measured volume effect — the standard price/volume split, mix included — the same
method as *Price* in the investigation, so both show it as a driver:
- **Volume** = each segment's budget revenue × (its own assets' volume ÷ plan − 1) — Upstream its fields, Downstream its
  refineries, Midstream its gas plant — within the filter
- **Price and margin** = the rest of the revenue gap
- **Cost inflation** = Opex budget × (cost index ÷ plan index − 1); **other Opex** = the rest of the Opex gap
- Without a cost index for the period, cost inflation is **n/a** (not a 0) and the whole Opex gap stays in the Opex rest
- No FX driver: revenue is booked in USD

**Upstream investigation (last month).** Budget → price → volume → lifting cost → other → actual for the Upstream fields:
- **Volume** = (actual − planned production, kboe) × budget revenue per planned boe; **price** = the rest of the revenue gap
- **Lifting cost** = field operating cost, actual against budget
- **Unexplained** (was "Other"; grey) = what is left of the EBITDA gap
- **Share of the KPI**: the variance of everything in the filter (the KPI that opened the pop-up) split into the Upstream
  fields' part and the other segments, e.g. *"Group EBITDA +11 vs budget = Upstream fields +19, other segments −8"*

**The four checks of the investigation** (side panel; each graded on its own, red when an input is missing):
- **Fields complete** — the Upstream fields in the filter against those with an actual, a budget and a planned volume for
  the month, e.g. *"4 of 4 fields complete"*; a field without one of them drops out of the bridge and is named:
  *"1 of 2 fields · left out: Brask field"*.
- **Ties to GL** — the bridge's actual and budget against the general ledger and the budget of the same fields, summed
  separately from the bridge: *"Ties to GL · difference 0.0 / 0.0"*, or *"Off GL · actual −7.0, budget −4.0"*.
- **Bridge adds up** — budget + price + volume + lifting cost + other = actual. Because *Other* is the remainder this
  always holds when nothing is missing, so it is only shown when it fails (*"Bridge incomplete · volume missing"*).
- **Explanation** — what the drivers explain and what is left unexplained (*Other*): *"Drivers +20.1 · unexplained
  −0.7"*; amber *"Unexplained … · above materiality"* when *Other* is larger than the organisation's materiality
  (Materiality, % of the budget, default 5 %, set in Admin). Hover a check to see what it compares.

The side panel's figures are to one decimal, so the gap, the budget, the actual and the checks add up on their face
(the chart's bars stay rounded to whole USD m).

**Units.** Daily rates become monthly quantities by the month's days (kboe/d × days = kboe); a rate averaged over several
months weighs each month by its days (the variance tree, the driver bridge and the investigation alike). Different products and
units are never added together. **Lifting cost per boe** = field operating cost × 1000 ÷ field production (kboe); a
higher lifting cost is unfavourable. Volumes and costs are as the production and ledger sources record them; the
sources do not state whether a joint-venture field (e.g. "JV 40%") is held gross or at the working-interest share.

**Forecast comparison.** "vs Approved forecast" compares with the **last approved forecast** — the newest forecast version that
is published or approved, never a working draft — shown to users as *"Last Approved Forecast (Oct)"*, by the month it
was approved. The variance tree, the investigation pop-up and the variance result read the same version.

**Materiality.** A variance needs commentary when it is material: in the cockpit above the organisation's absolute
materiality, **Admin → Modules → Budgeting & FP&A → Materiality (USD m)** (default USD 5 m); the KPI says which
threshold it used ("above USD 5 m"). Testing the absolute **and** the percentage threshold against every variance, not
only those with commentary, comes with the WS4 worklist (M2 FF-V-08).

## 4. What you see

| Output | Content |
|---|---|
| KPI row | actual vs budget for the last month and the period; material variances; variances without accepted commentary; open flagged postings; share of AI suggestions accepted |
| Variance tree | entity → cost centre → GL account (or asset for volumes), per metric, against budget, prior year or forecast; under each comparison the four largest GL accounts **for that comparison** per cost centre, and an **"Other accounts (n)"** line with the rest, last and in grey, so every cost centre adds up |
| Last month, budget to actual | the month's EBITDA by P&L line |
| EBITDA vs budget by driver | the driver bridge of §3 |
| Lifting cost per field | actual vs plan, USD/boe |
| Anomalies, commentary | the registers, with status and owner |
| Variance Investigation | the Upstream bridge, its share of the KPI, by field, trend, key metrics, and the four checks (fields complete, ties to GL, adds up, explanation) |
| ✦ Analyse | AI Insights per card: a review aid; every figure is checked against the card's rows and never changes one. A stored analysis whose figures have changed since says **"Out of date … Not for sign-off"** under its headline and is checked against the figures as they are now |

**Waterfall labels.** Every bar of a budget-to-actual waterfall shows its own figure. In whole numbers when the whole
numbers add up from the start to the end bar; otherwise every label is shown to one decimal (e.g. the Upstream bridge:
1,252.5 → +90.6 −16.0 −54.5 −0.7 → 1,271.9). A step without a figure shows **"n/a"** with *"Incomplete bridge: … not
available"*, never a 0.

**One variance result for every surface.** The dashboard, the Work widgets, the workspaces' evidence (e.g. WS4
Variance & Commentary) and the AI agents read the same variances: the Performance & Variance dashboard's own figures,
each with its metric, unit, the direction that is good news, scope, period, the comparison and the plan version behind
it (e.g. *Budget FY26 v4, locked*; *Latest estimate LE-10, working*), coverage (lines, lines missing), the bridge's
unexplained remainder and its checks, and the row it comes from. The Variance & Commentary agent takes its variances
from there and does not calculate its own; a figure it cites in a workspace is re-checked and marked out of date when
the dashboard's figure changes.

## 5. Controls

- Read-only: no posting, no approval from the screen; commentary is accepted in the workflow by the named owner.
- A person sees only the entities and business units they have access to.
- Every figure on the screen is a row of the engine's result or arithmetic on such rows.

## 6. Agreed definitions (owner, 22 November 2026)

| Topic | Definition |
|---|---|
| Forecast comparison | the last approved (published) forecast, shown as **"Last Approved Forecast (Sept)"** |
| Lifting cost | field operating cost ÷ field production; refinery and retail excluded |
| Revenue bridge | volume at the budget price; price = the rest; residual shown, never hidden |
| Materiality | absolute **and** percentage threshold, configurable per organisation |
| Missing comparison | "not available" with its coverage, never a partial figure presented as complete |
| Year to date | closed months of the fiscal year only |

## 7. Known limitations

| Limitation | Effect for you | Fixed in |
|---|---|---|
| The AI headline and the KPI row are in whole numbers; the bridge, its side panel and the key metrics in one decimal | "price gains of 90.65" (AI) and +90.6 (bar) are the same figure, rounded differently | M2 (one precision per screen, AI text checked against it) |
| Upstream on the tree (the whole entity, e.g. +21.0) and "Upstream fields" in the investigation (e.g. +19.4) are different scopes | the difference (non-field cost centres) is not shown as a line | M2 |
| The forecast's name ("Last Approved Forecast (Oct)") is in the tree's ⓘ text, the variance result and the AI agents' answers, not on the card's face (no status chips on dashboards) | you read which forecast it is in the ⓘ, not at a glance | later UI step |
| The rest-of-year outlook line of the trend card still shows the newest forecast version (with its status) | it is the outlook, not a variance comparison | — (by design) |
| Materiality counts only variances that already have commentary, against the absolute threshold | a material variance without commentary is not counted | M2 FF-V-08 (WS4 worklist) |
| A field with a planned volume of zero (e.g. shut in by plan) has no volume driver | it is counted as left out by the "fields complete" check | M2 (volume contract) |
| Joint-venture fields: gross or working-interest basis is not stated | lifting cost per boe and the volume driver can mean different things | data contract (to confirm with the source owner) |
| The flagged-posting register does not record who or what flagged each posting (rule, model or person) | the screen says so instead of naming an agent | data contract (a detection column from the source) |

## 8. Release notes

### M2 FF-V-09 — Accepted cases in Company Brain · 22 November 2026 · *released*
- Accepted variance cases are certified [Company Brain](COMPANY_BRAIN.md) facts, read by the Chief of Staff. This
  completes M2.

### M2 FF-V-08b — Case review · 22 November 2026 · *released* (PR #30)
- A case can now be reviewed end to end — drivers supported or unexplained, commentary, budget owner, acceptance (G1) —
  see [WS4 Variance & Commentary workspace](VARIANCE_COMMENTARY_WORKSPACE.md).

### M2 FF-V-08a — Variance cases · 22 November 2026 · *released* (PR #29)
- The material variances of the last closed month are now **cases** with versions, in a **Variance worklist** below this
  dashboard — see [WS4 Variance & Commentary workspace](VARIANCE_COMMENTARY_WORKSPACE.md). Materiality is applied on both
  counts (amount **and** share of budget), so VE-P1-03 is complete for the cases.

### M2 FF-V-07 — AI integrity · 22 November 2026 · *released* (PR #28)
- **An out-of-date AI analysis says so.** A saved analysis whose figures have changed since (e.g. the Upstream
  investigation's, written on 19 November before the bridge changed) now shows **"Out of date: the figures changed
  since this analysis was written. Not for sign-off — refresh to write it again."** directly under its headline (before:
  a small note at the very bottom). Its figures are checked against the tile as it is now, and the result is marked
  not for sign-off for anything that signs off later (WS4).
- **Flagged postings are not presented as found by AI.** The register is loaded with the data and does not record
  whether a rule, a model or a person flagged a posting. Before: "Flagged by the Variance & Commentary Agent" and the KPI
  "AI suggestions accepted"; now: "Flagged postings in the finance register … whether a rule, a model or a person
  flagged each one is not recorded" and **"Suggested fixes accepted"** (same 77.8 %, 14 of 18).
- **Business review** (CFO / Head of FP&A perspective): applied — the out-of-date headline is dimmed so it is not quoted
  as current. Recorded: list which figures changed and by how much in the warning (a figure that no longer holds is
  already shown as "Not in the data").

### M2 FF-V-06 — Measured drivers and rests · 22 November 2026 · *released* (PR #27)
- **The unexplained part is marked.** In "EBITDA vs budget by driver", *Other Opex* (−54.5, October) — the Opex gap the
  cost index does not explain — is now **grey** and named **"Other Opex (unexplained)"**, with a note under the chart.
  In the Upstream investigation "Other" is now **"Unexplained"** (−0.7, grey), also as a driver tab. One word
  everywhere: unexplained — what a reviewer will mark as supported or unexplained in WS4 (FF-V-08).
- **Readable labels.** The bars' names wrap onto two lines instead of being cut off ("Price and mar…" before).
- **A missing input is not 0.** Without a cost index, cost inflation shows **n/a** instead of a 0 driver (before it
  silently disappeared into the Opex figure).
- **Volumes by days.** The variance tree averages a daily rate over several months by days, not by the number of months
  (e.g. October 31 days and November 30: 6.08 kboe/d instead of 6.0). Same figures for a single month.
- **Business review** (CFO / Head of FP&A perspective): applied — one word ("unexplained") instead of three, labels
  that are no longer cut off, and price treated alike on the card and in the investigation (both: the revenue gap
  after the measured volume effect, a driver).

### M2 FF-V-05 — Comparison governance · 22 November 2026 · *released* (PR #26)
- **"vs Forecast" compares with the Last Approved Forecast.** Before, the variance tree compared with the newest
  forecast version, the working draft LE-10; for a closed month that draft equals the actuals, so every line showed
  **0** (October: Upstream 0). Now it compares with **LE-09, "Last Approved Forecast (Oct)"** — the newest published
  version (Upstream **+22**, Midstream & Corporate −7) — the same version the investigation pop-up and the variance
  result use. *(Owner decision 22 Nov 2026; the fixture case is "(Sept)": the label follows the month approved.)*
- **Materiality is the organisation's setting.** The "Material variances" count used a fixed USD 5 m; it now uses
  **Admin → Modules → Materiality (USD m)** (default 5, same figures today) and says the threshold it used.
- **The control says it:** the tree's toggle and the pop-up's column read **"vs Approved forecast"** (before "vs
  Forecast"); a line without one reads "No approved forecast".
- **Business review** (CFO / Head of FP&A perspective): applied — the comparison is named on the control. Recorded:
  the month and version on the card's face (later UI step); the tree's Upstream (+22, the entity) against the pop-up's
  Upstream fields (+20.9) — different scopes, labelled, reconciliation line in M2; % and absolute materiality combined
  in FF-V-08.

### M1 FF-V-04 — One variance result · 22 November 2026 · *released* (PR #25)
- **The bridge shows each step's own figure.** Before, the Upstream bridge printed Price as **+92** (the whole-number
  rounding rest was moved into the largest step so the labels reached the actual), while the AI headline said "price
  gains of 90.65". Now the labels are one decimal when the whole numbers do not add up: **1,252.5 → +90.6 −16.0 −54.5
  −0.7 → 1,271.9**. A step without a figure shows "n/a" and "Incomplete bridge" instead of a 0. *(Correction of the
  FF-V-03 note below: the AI headline's 90.65 was right; the bar was wrong.)*
- **One precision in the pop-up.** The key metrics are one decimal too (Upstream EBITDA 1,271.9, +19.4 vs budget), and
  the table says it covers the **Upstream fields**.
- **One variance result for screen, workspaces and AI agents.** The Variance & Commentary agent now reads its variances
  from the dashboard's own result — with the plan version and status of every comparison (*Budget FY26 v4, locked*;
  *Latest estimate LE-10, working*), coverage and checks — instead of calculating them itself, and names the version
  whenever it cites a comparison. FP&A workspace evidence (WS4) cites the same statements and marks them out of date
  when the dashboard's figure changes.
- **Work widget "EBITDA by entity":** an entity without a budget variance was drawn with budget = actual; it is now
  shown without a budget, with a note.
- **Business review** (CFO / Head of FP&A perspective): applied — one decimal in the pop-up's table, "Upstream fields"
  named, the plan version and status said with every comparison the agents cite. Recorded for M2: one precision for
  the AI text and KPI row, a line reconciling Upstream entity to Upstream fields, "Other" renamed "Unexplained", the
  working-draft status on the screen (§7).

### M1 FF-V-03 — Honest checks · 22 November 2026 · *released* (PR #24)
- **Four checks instead of one badge.** Before, the investigation showed **"Calculation reconciled"**, which could not
  fail: *Other* is the remainder of the gap, so budget + drivers always equals actual, and a missing figure was read as
  0. Now four checks are graded separately — fields complete, ties to the general ledger, bridge adds up, explanation —
  and each turns red when its input is missing (§3). Corvane, last month: *"4 of 4 fields complete"*, *"Ties to GL ·
  difference 0.0 / 0.0"*, *"Drivers +20.1 · unexplained −0.7"*. Tested: a field without volume now shows *"1 of 2
  fields · left out: Brask field"* and *"Off GL"*, while the old badge would still have said reconciled.
- **Figures that add up on their face.** The side panel is to one decimal: before *"+19 · budget 1,252 → actual
  1,272"* (which reads as 20), now *"+19.4 · budget 1,252.5 → actual 1,271.9"*; the share line *"Group EBITDA +11.0 =
  Upstream fields +19.4, other segments −8.4"*.
- **Unexplained is graded against materiality** (the organisation's setting, default 5 % of the budget), not a fixed
  share of the gap.
- Behind the screen: a module that provides both its ledger and its cockpit data now builds each dashboard with its own
  part's settings (no effect for Corvane today; it prevents wrong figures once both are bound).
- **Business review** (CFO / Head of FP&A perspective): applied — one-decimal figures that foot, the ledger tie shows
  the difference, left-out fields named, "unexplained" graded against materiality, the always-true arithmetic check
  shown only when it fails. Recorded: the AI headline's figures (FF-V-04: the headline was right, the bar wrong); zero planned volume (M2); one collapsible
  "checks" chip on phones and drill from a failed check to its rows (later UI step).

### M1 FF-V-02 — Comparisons and missing figures · 22 November 2026 · *released* (PR #23)
- **Missing is not zero.** Before, production under "vs Forecast" showed the *budget* variance (e.g. Upstream
  −11.7 kboe/d) because there is no volume forecast; now it says **"No forecast"**. A cost centre or entity with only
  some forecast lines says **"Partial · 6 of 8 lines"** instead of a partial variance. The pop-up shows "n/a" where a
  comparison is not provided (before "—", which could be read as 0).
- **Each comparison shows its own largest accounts.** Under "vs Prior year" or "vs Forecast" the tree now lists the
  four largest GL accounts *for that comparison* (e.g. "Lifting and field operations" appears under vs Prior year),
  not the budget's, always four (also when they are 0). An **"Other accounts (n)"** line — last, in grey — holds the
  rest, so every cost centre adds up under every comparison (e.g. Field A vs Prior year: the rows used to add up to +168
  against a +140 total; now +140).
- **Pop-up chips** show their unit ("16 USD m", "12 variances") and "· all regions" where the source has no region.
- **Colours in the key metrics:** a change good for profit is green, a bad one red — a higher lifting cost is now red
  (before, every change was black).
- **Business review** (CFO / Head of FP&A perspective): *accept with changes*; applied in this release: "No forecast" /
  "Partial" wording, "n/a" in the pop-up, "Other accounts (n)" last and grey, always four accounts per comparison.
  Recorded for M2: the tree and the pop-up reading different forecasts (§7).

### M1 FF-V-01 — Scope and units · 22 November 2026 · *released* (PR #22)
- **Production in the Upstream investigation** counts only the Upstream fields in the filter. Before, oil fields
  (kboe/d), the refinery (kbbl/d) and retail (ML) were added: e.g. 47,841 kboe became 13,341 kboe.
- **Lifting cost per boe** is now consistent with the fields: e.g. 10.42 → 37.36 USD/boe (fields show 30–43).
- **The region filter reaches every figure that carries a region:** production and the volume driver follow it
  (North Sea: 47,841 → 1,990 kboe). The North Sea year-to-date driver bridge moves slightly as a result (volume −96 →
  −98, price and margin +331 → +333). KPIs **and the items of the commentary and anomaly cards** whose source has no
  region say **"· all regions"**.
- **The investigation states which part of the KPI it explains**, at the top of its side panel: *"Group EBITDA +11 vs
  budget = Upstream fields +19, other segments −8."* Its production and lifting cost say "· last month".
- **Business review** (CFO / Head of FP&A perspective): *accept with changes*; the three changes it asked for are in
  this release (period labels, "· all regions" on the cards, the clearer share line). Its other points are listed in §7.
- **The volume driver works for every organisation:** it reads each entity's segment instead of one company's codes.

### M0 FF-V-00 — Independent test baseline · 22 November 2026 · *released*
- Nothing changed on screen. A fictional test company with hand-calculated expected results now checks every variance
  figure automatically. It proved the defects listed in §7 and those fixed in FF-V-01 with exact figures.
- Agreed definitions recorded (§6), including the forecast comparison "Last Approved Forecast (Sept)".
