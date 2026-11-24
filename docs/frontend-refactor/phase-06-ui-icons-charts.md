# Phase 6 — Generic UI components, icons, charts

**Goal:** one design-system library that every feature composes, in a fixed folder convention. **The components are shadcn/ui** (Radix + Tailwind + `cva`),
copied into `components/ui/<Name>/`, owned by us and restyled to match today's components exactly, through the alias variables in `core/theme/shadcn.css` (Phase 5). The existing design is not changed: a shadcn
component adapts to the old look, never the reverse. Start each generic component
from its shadcn equivalent (Button, Input, Select, Dialog, Popover, Tooltip, Tabs, Table, Badge, Skeleton, Toast, Switch, Checkbox, Card, DropdownMenu …)
and only build one from scratch when shadcn has none (DotNumber, EmptyState, InfiniteScroll, SqlBlock, DataTreeSelect).

## Convention

```text
components/ui/Button/
  Button.tsx          arrow-function component, typed props, forwards ref, no data fetching, no t() of its own content (labels come in as props), no business logic
  Button.module.css   its look, tokens only
  Button.test.tsx     renders, variants, a11y role/name, keyboard, disabled
  index.ts            export { Button } from './Button'; export type { ButtonProps } from './Button';
```
- No root barrel `components/ui/index.ts` that re-exports everything (hurts tree-shaking and server/client splits):
  import `@/components/ui/Button`.
- A client-only component starts with `'use client'`; a component that does not need it does not have it.
- Props for variants are unions from the component (`variant: 'primary' | 'ghost'`), replacing `enums/button.ts`,
  `enums/text.ts`, `enums/toast.ts`, `enums/popover.ts`, `enums/progressBar.ts`, `enums/skeleton.ts`,
  `enums/emptyState.ts` (UI enums leave `enums/`; domain enums move next to their service).

## Inventory to migrate (`common/` → `components/ui/` and `components/layout/`)

- **ui:** Button (+ CopyButton, SelectButton as variants or siblings), Text, Label, Spinner, Skeleton, ProgressBar,
  Toggle, Toast, Popover, PopoverMenu, Modal (+ ConfirmModal; the domain modals — ColumnAttributes, DataDetails,
  Relationships, SqlAttributes, CreateNewItem, WithSteps — go to their features), Table, TagInput, SearchInput,
  EmptyState, FileUpload, InfiniteScroll, PropertyRow, SqlBlock, DataTreeSelect, CertificationBadge/Select,
  DetailLinkButton, OwnerLabel/OwnersSelect (feature, not ui).
- **layout:** NavRail, AppTopBar, UserMenu, LanguageToggle, Breadcrumbs, SidePanel, BackPanelLayout, GlobalSearch*
  (feature `search`), SinglePageView/Composer (1,448 lines — split; feature).
- **motion (keep behaviour exactly — root `CLAUDE.md` liquid motion rule):** `components/common/PageTransition`,
  `PopupMotion`, `RouteSkeleton` → `components/motion/`.
- **figures:** `DotNumber`, `DotOrText` (from `components/dots`) → `components/ui/DotNumber`.
- **dashboard shells** (`InsightModal`, `AnalyseModal`, `DashboardSwitcher`, `PackDashboard`) stay feature components
  under `features/packs` but use the ui library; they move in Phase 8.
- `@nvidia/foundations-react-core` (Tooltip, Spinner, Tabs, etc.): wrap each use behind our component so a future
  swap is one file; keep the dependency.

## Icons — `components/icons/`
- Today: `common/icons/` (Icon + `svg/`), `adapters/ui/icons.tsx`, 70 files with inline `<svg>`, `public/nodes`,
  `assets/images/placeholders.tsx`, the ontology node icons skill (`.claude/skills/ontology-node-icons`).
- Target: `components/icons/svg/*.svg` (SVGR is already configured in `next.config.ts`) + `registry.ts`
  (`name → component`) + `<Icon name size label />` (decorative by default, `aria-label` when `label` given).
  Each inline `<svg>` that is an icon moves into the registry; an `<svg>` that is a chart or illustration moves to
  `components/charts` or `components/illustrations`.
- Delete `adapters/` once its icon mapping is in the registry.

## Charts — `components/charts/`
- Today: `components/packs/charts.tsx` (3,751 lines: LineChart, ChartToggle, donut, paired bars, columns, radar,
  ranked lists, `PALETTE`), `components/ResultChart/` (agent-authored chart fences, 21 files, has `parse.test.ts`),
  `components/charts/HoverTip.tsx`, charts inside `fpa`, `predict`, `eclRiskPage`, `fpaCockpit/boards.tsx`.
- Target, one folder per chart: `LineChart/`, `BarChart/`, `ColumnChart/`, `PairedBars/`, `Donut/`, `Radar/`,
  `RankedList/`, `Waterfall/`, `Sparkline/`, plus `shared/` (scales, axis, `HoverTip`, legend, `palette.ts` reading
  `--ff-series-*` through `cssVar`), each with module CSS and a test (renders the right number of marks for given
  data, empty state, negative values red, RTL keeps left-to-right geometry as the Arabic rule says).
- `ResultChart` keeps parsing fences but renders through these charts.
- Split `charts.tsx` export by export; keep a temporary `packs/charts.tsx` that re-exports, so the dashboard hard rule's
  path keeps working until Phase 8 updates the rule text.

## Acceptance
- [ ] Every component in `components/ui` follows the 4-file convention with a passing test.
- [ ] No inline `<svg>` outside `components/icons`, `components/charts`, `components/illustrations`.
- [ ] `common/` and `adapters/` deleted (or only re-exports with a removal date in Phase 10).
- [ ] Dashboards, chat result charts and FP&A screens render in the smoke suite; chart tests assert marks, empty state, negative values and RTL geometry.
