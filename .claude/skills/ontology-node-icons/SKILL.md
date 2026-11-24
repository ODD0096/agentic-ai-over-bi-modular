---
name: ontology-node-icons
description: Draw a custom isometric node icon (white rounded isometric tile + white 3-D object on top) for the Ontology explorer (/exploration) and add it to the node library. Use whenever a new kind of node appears on the explorer canvas, a module adds tables or terms of a business kind the library has no icon for (e.g. "Fixed Asset", "Contract", "Payroll"), a node shows the neutral database-cylinder tile where a specific icon would read better, or anyone asks for a new or changed node icon.
---

# Ontology node icons — the isometric node library

The owner's look (12 Nov 2026): a soft, white **isometric** ontology map. Every node on the explorer canvas is a
rounded white isometric tile with a light-grey 3-D icon on it; the name is a white pill under the tile; the focused
node glows soft yellow; edges are thin light-grey lines with a dot at their middle, on the light dot grid.

Where things live:

| What                                                       | Where                                                                     |
| ---------------------------------------------------------- | ------------------------------------------------------------------------- |
| The generator (geometry, primitives, every icon's drawing) | `.claude/skills/ontology-node-icons/generate.mjs`                         |
| The empty tile to draw on by hand                          | `.claude/skills/ontology-node-icons/template.svg`                         |
| The icon files Sigma loads                                 | `frontend/public/nodes/<kind>.svg`                                        |
| Which node gets which icon (kinds, keywords, variants)     | `frontend/components/explorationPage/nodes/nodeLibrary.ts`                |
| The canvas (Sigma image program, label pill, edge dots)    | `frontend/components/explorationPage/graph/GraphCanvas.tsx`               |
| The legend's tiles                                         | `LegendItem` in `frontend/components/explorationPage/ExplorationView.tsx` |

## 1. The visual spec (every icon keeps it, so tiles line up)

**Canvas.** `viewBox="0 0 240 200"`, `width="480" height="400"` (twice the viewBox, so the texture is crisp
when zoomed). Self-contained: one `<style>`, `<defs>` with the two blur filters, the cylinder gradient and the
`rightHalf` clip; no external references, no web fonts (text uses `Helvetica, Arial, sans-serif`).

**Isometric math (true isometric, 30°).** A ground point `(x, y)` at height `z` lands on screen at

```
sx = 120 + (x − y) · cos30°      (cos30° = 0.866)
sy = 118 + (x + y) · sin30° − z   (sin30° = 0.5)
```

`x` runs to the lower right, `y` to the lower left, `z` up. The tile's top face is the ground `z = 0`, centred on
screen `(120, 118)`. In the generator this is `P(x, y, z)`.

**The tile.** `TILE = { half: 58, thick: 12, round: 7 }`: the top face is the rhombus with corners
`P(±58, ±58)` → left `(19.5, 118)`, top `(120, 60)`, right `(220.5, 118)`, front `(120, 176)`; the slab is 12 deep
(front corner bottom at y = 188). Corners are rounded by drawing each face with a round-joined stroke of its own
fill colour, `stroke-width = 2 × round = 14`. Draw order: shadow → halo → silhouette (left side colour) → the
silhouette again clipped right of x = 120 (right side colour) → top face → a 1 px hairline along the top face's
front edges.

**Light and colours** (light from the top left; class names are the contract — `nodeLibrary.ts` restyles them
for dark, focused and dimmed, so never hard-code a fill on a shape, always use a class):

| Class              | Role                                                           | Light                                   | Dark (override)                   |
| ------------------ | -------------------------------------------------------------- | --------------------------------------- | --------------------------------- |
| `.tt`              | tile top                                                       | `#ffffff`                               | `#2a2c31`                         |
| `.tl`              | tile left side (and silhouette)                                | `#eceef1`                               | `#1e2024`                         |
| `.tr`              | tile right side                                                | `#dfe2e7`                               | `#18191c`                         |
| `.te`              | hairline on the top's front edges                              | `#e6e8ec` 1 px                          | `#363940`                         |
| `.sh`              | soft shadow (blur 7, offset +5, +8)                            | `#1c1c22` at 16 %                       | black 55 %                        |
| `.halo`            | focus glow behind the tile (blur 9)                            | `#F2DC3B`, hidden (opacity 0)           | —                                 |
| `.a` / `.b` / `.c` | object top / left face / right face                            | `#ffffff` / `#eff1f4` / `#dde0e6`       | `#62666f` / `#51555e` / `#42454d` |
| `.k`               | object outline (add to every object face)                      | `#c4c9d1`, 1.1 px, round joins          | `#80858f`                         |
| `.d` / `.ds`       | small dark details (dial, text, arrows) fill / stroke 2.2 px   | `#a3a9b3`                               | `#c2c6cd`                         |
| `.ln`              | ruled lines (ledger lines, document lines) 1.6 px              | `#c4c9d1`                               | `#9a9fa8`                         |
| `.y` / `.yk`       | the one accent: a small detail only (bookmark, ring, one cell) | `#F2DC3B` (`.yk` with a `#d8c12d` edge) | same                              |
| `.cb0` / `.cb1`    | cylinder body gradient stops (left → right)                    | `#f3f4f6` → `#d9dce2`                   | `#62666f` → `#42454d`             |

States (built at runtime in `nodeLibrary.ts` by appending a `<style>` to the file, never separate files):
**focused** = halo at 60 % + cream tile (`#fff7d2` top, `#f6ecbd` / `#ebdd9d` sides, yellow hairline);
**dimmed** = the whole drawing at 30 % opacity; **dark** = the dark column above.

**The object.** Stands on the top face, inside the ground square `−46…46` in x and y (so it never hangs over the
tile's edge), at most ~95 units tall (top of the object no higher than y ≈ 12 on screen). One object or a small
group, readable at 60 px: a silhouette first, details second. Yellow on at most one small detail. White and
light greys only; no other colours, no gradients except the cylinder gradient.

**The label pill** (drawn by the canvas, not in the SVG): a white rounded pill (`#ffffff`, 1 px `#e4e6ea` edge,
soft shadow; dark `#2a2c31` / `#3a3d44`), ink text `#1c1c1f` 600 weight, font 10–14 px by node size, the full
name, centred under the tile's front corner (`LABEL_PILL_OFFSET = 0.7` of the node size below its centre). The
focused node's pill has a yellow edge.

## 2. Recipe: draw a new icon

1. **Pick a kind id** — snake_case, the business noun (`fixed_asset`, `contract`, `payroll`). Check the library
   list below first: reuse an icon when the concept is the same thing (a "Supplier" is `people`, not new).
2. **Sketch it in boxes and cylinders.** Most finance objects are a few primitives: a stack of discs (money), boxes
   (buildings, safes, cubes), a thin standing slab (documents, cards, bubbles). Decide which faces show the
   detail: the **left face** (constant y, faces the viewer on the left) is the brightest side wall, best for text
   and dials.
3. **Add an entry to `ICONS` in `generate.mjs`**, drawing back to front (smaller `x + y` first):

   ```js
   fixed_asset: {
   	title: 'Fixed asset (a machine on a pallet)',
   	draw: () =>
   		box(-40, -34, 0, 76, 64, 6) +                       // pallet
   		box(-30, -24, 6, 52, 40, 40) +                      // machine body
   		cyl(8, -4, 46, 10, 16) +                             // a stack on top
   		`<g transform="${onLeftFace(P(-30, 16, 46))}">` +   // detail on the left face, 2-D coords
   		`<rect class="d" x="8" y="10" width="16" height="10" rx="2"/></g>`,
   },
   ```

   Primitives (all in ground units, see the file): `box(x, y, z, w, d, h, {top,left,right})`,
   `cyl(x, y, z, r, h, {top, ring})` (`ring: 'y'` adds a yellow band), `ground/leftFace/rightFace(...)` flat quads,
   `line(P(...), P(...), cls)`, `slabLeft(origin, depth, pathD)` (a 2-D path extruded toward the viewer — documents,
   bubbles, cards) and the transforms `onLeftFace(o)`, `onRightFace(o)`, `onGround(o)` that map a flat 2-D drawing
   (u right, v down) onto a face plane — use them for text, dials, grids.
   Drawing by hand instead? Copy `template.svg`, put the object inside `<g class="obj">`, keep the classes.

4. **Generate:** `node .claude/skills/ontology-node-icons/generate.mjs` (or `… generate.mjs fixed_asset` for one).
   It writes `frontend/public/nodes/<kind>.svg` and refreshes `template.svg`.
5. **Register it** in `frontend/components/explorationPage/nodes/nodeLibrary.ts`: add the id to `NodeIconKind`
   and an entry to `NODE_LIBRARY` — `title` (what it shows) and `keywords` (regexes over the node's name, lower
   case, `_`/`-`/camelCase split into spaces). **Order matters**: the first entry whose keywords match wins, so put
   a specific concept before a general one ("purchase requisition" before "purchase order", "journal" before
   "ledger"). A kind a module declares outright can be passed as `explicitKind` to `resolveNodeIcon`.
6. **Check it** (below), then run `cd frontend && pnpm exec tsc --noEmit -p . && pnpm exec eslint
components/explorationPage && pnpm exec prettier --write components/explorationPage`.

## 3. How to check an icon

- **Contact sheet:** render every file in `frontend/public/nodes/` side by side on the dot grid (an HTML page of
  `<img>`s, screenshot with Playwright — `require('<path>/node_modules/playwright')`, `page.goto('file://…')`).
  The new tile must line up with the others: same tile, same light, object inside the tile, no colour but the
  one yellow detail, readable at 120 px wide.
- **States:** also look at it focused, dimmed and dark — paste the style overrides from `nodeLibrary.ts`
  (`DARK_STYLE`, `FOCUSED_STYLE`, `DIMMED_STYLE`) into a copy before `</svg>`.
- **In the app:** open `/exploration`, find a node of that kind (search box), check the tile, the pill, hover,
  click (focused glow) and the dark theme; screenshot at 1440 px and 390 px.

## 4. The library (12 Nov 2026)

| Kind                   | Shows                                                 | Picked by (name keywords)                                                                      |
| ---------------------- | ----------------------------------------------------- | ---------------------------------------------------------------------------------------------- |
| `purchase_requisition` | a card with a $ sign                                  | requisition, PR                                                                                |
| `purchase_order`       | stacked discs with yellow rings                       | purchase order, PO                                                                             |
| `invoice`              | a standing document with lines and a folded corner    | invoice, bill(ing), receivable, payable                                                        |
| `journal`              | a closed book with a yellow bookmark                  | journal, entry/entries, posting                                                                |
| `general_ledger`       | stacked ledger sheets with a bar chart                | ledger, GL, trial balance                                                                      |
| `cost_center`          | stacked coins                                         | cost center, cost, expense, spend                                                              |
| `budget_control`       | a desk calendar with a grid                           | budget, forecast, plan(ning), commitment                                                       |
| `balance`              | scales                                                | balance, reconcil…                                                                             |
| `business_unit`        | office buildings                                      | business unit, segment, entity, company, division, department, branch, org…                    |
| `goods_material`       | stacked cubes                                         | goods, material, inventory, product, item, stock, SKU, warehouse                               |
| `people`               | two figures                                           | customer, vendor, supplier, person, people, employee, position, user, client, staff, headcount |
| `currency`             | an upright € coin, a coin stack and an exchange arrow | currency, FX, exchange rate                                                                    |
| `account`              | a safe with a dial                                    | account, COA, bank, cash, debt, loan, facility                                                 |
| `calendar`             | a tear-off date block ("31")                          | date, calendar, period, fiscal, month, year, time                                              |
| `term`                 | a speech bubble                                       | default for a semantic-layer term whose name matches nothing                                   |
| `schema`               | stacked layers                                        | schema nodes                                                                                   |
| `column`               | a pillar of cells                                     | column and column-attribute nodes                                                              |
| `sql`                  | a code card `</>`                                     | SQL, SQL-attribute and custom-analysis nodes                                                   |
| `generic`              | a database cylinder                                   | default for a table whose name matches nothing                                                 |

Tables and terms are named by keyword (then their synonyms, for terms); structural nodes (schema, column, SQL…)
always keep their own icon. Keep this table in step with `NODE_LIBRARY` when you add a kind.
