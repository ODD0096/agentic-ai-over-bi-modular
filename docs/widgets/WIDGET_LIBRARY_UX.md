# Widget Library — screens, pop-ups and responsive contract (Step 02 §6, §7, §9)

Design rules: `.claude/skills/frontier-design-system/SKILL.md` and `CLAUDE.md` hard rules. Where the spec says
"drawer", the design system wins: every preview and inspector is a **centered glass pop-up**, never a side drawer.

## Routes

| Route | Component | Who |
|---|---|---|
| `/widgets` | `components/widgets/WidgetLibrary.tsx` | every signed-in member (the API shows only what they may read) |
| `/admin/widgets` | `components/admin/AdminWidgets.tsx` | administrators (Admin layout); actions re-checked by the API |
| `/dashboards` (nothing set up) | `components/packs/AllDashboards.tsx` | calm empty state → Widget Library + the person's own dashboards |
| `/dashboards/mine/<id>` | `PackDashboard` → `CustomDashboard` | a widget tile opens `WidgetTileInspector` |

Nav: **Widget library** under Analyse in `common/NavRail.tsx`; **Widgets** in `components/admin/AdminShell.tsx`.

## /widgets

- Page fits the view: header (eyebrow "Analyse", title "Widget library", one sentence), a filter bar (search; the view
  *All widgets / My widgets* — the one accent on the page marks the current view; categories with counts, ink when
  chosen, scrolling sideways inside their own strip with a fade), then the results box, which scrolls **inside itself**.
- Cards (glass, squircle/28 px, three across → two below 1100 px → one below 700 px): bold-ink title, the business
  question (two lines), a small live preview of the real result in the reader's scope (or a calm status: "Not ready
  yet ⓘ"), one quiet basis line (value classes in words, "actuals to Oct 2026"), and a muted meta line (provider kind ·
  value classes · owner). No status pills, no ratings.
- A card opens the **preview pop-up** (`WidgetPreview` → `WidgetInspector`): eyebrow `FIN-02 · revision 1`, title, the
  business question as headline, the supported filters (selects from the revision's `filter_schema`; entity and
  business unit list only the reader's own scope), the result expanded, figure chips (Status, Shows, Actuals to,
  Currency, Scope), "How it is made" (description, definitions, registered metric versions, sources, checks and limits,
  result hash and provenance tier), and actions: **Add to dashboard** (the accent; lists the person's own dashboards or
  creates "My widgets", saves the instance, places it, opens the dashboard) and **Save to my library**.
- Zero-data: the reason is said in words ("No approved forecast for this organisation: …", "This view needs group-level
  FP&A scope", "Definition only: …") — never a zero, never an example value, never a red box.
- Search covers title, question, tags and synonyms; a widget you may not read is in no result and no count.
- Search, view and category stay while a pop-up is open (it sits over the page).

## /admin/widgets (Widget Studio)

Registry overview (published revision, latest revision and its lifecycle, validation, usage) → per definition:
revisions table, Validate, Publish (reason dialog; disabled unless validated and you may publish; four eyes enforced by
the API), Retire (with impact), Roll back to an earlier published revision, Compare, Audit trail, Propose a revision
(JSON of the definition; the server validates it). Below: the reserved catalog, legacy FP&A mapping (dry run / record
alias map / parity in your own scope) and the existing forecast `WidgetStudio`. Admin keeps the Admin shell's own look.

## Inspector and status contract (§9.2)

- The inspector shows the **same result** (no second query with other filters); filters change only in the library
  pop-up. Escape and the round × close it; focus returns to the page.
- `WidgetStatus`: plain text + ⓘ for the reason on cards; the full reason in a pop-up. QUALIFIED results say their
  limits behind the ⓘ.
- Value classes are always words: Actual, Approved budget, Official forecast, Draft, Simulation, Calculated, AI
  explanation.

## Responsive and accessibility (§9.1, WL-T23/T24)

Built for 1440 / 1024 / 768 / 390 px without page-level sideways scroll: the grid collapses to one column, the
category strip scrolls inside itself, tables and charts scroll inside their own box. Cards are keyboard operable
(Enter/Space), pop-ups close on Escape. **NOT VERIFIED in a browser in this step**: no dev server was started
(instruction); screenshots at 1440 and 390 px in light and dark, the ✦/accent check and console errors are for the
integrator (routes above). Placement (layout) changes reuse `DashboardGrid` unchanged.

## Not done (P0 scope)

- Favourites, organisation-wide sharing UI and "Propose revision" for non-admin editors in the library (the API exists
  for drafts; the button is in Admin only) — NOT DONE.
- "Add widget" from a dashboard's own edit mode (the existing tile library dialog) — NOT DONE; add from `/widgets`.
- Screen density composition of §11.2 (max 4 KPI + 1 main + 1 AI + 2 supporting) is a Step 08 page rule — NOT DONE.
