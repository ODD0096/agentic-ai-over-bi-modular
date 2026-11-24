# Phase 5 — Theme tokens and the styling system

**Goal:** keep the current look exactly, but make every design value come from one typed source, so a visual change
is a token change, not a CSS hunt.

## Today
- `app/globals.css`, 4,040 lines: Tailwind import, `@theme`, `@layer base`, dark/light (`data-theme`), palettes
  (`data-palette`, incl. `custom` set from the organisation's brand in `app/layout.tsx` `brandOf()`), ~296 custom
  properties (`--ff-*`, `--ff-series-1…8`, `--ff-page-*`, `--ios-spring`, `--ff-liquid*` …), and **feature styles**
  (chat, nav rail, ResultChart, Arabic layer, personalisation, voice, sidebar, login …).
- 61 `.module.css` files, Tailwind classes in ~100 files, 558 inline `style={{}}`, 310 hex colours in TSX.
- `@nvidia/foundations-react-core` components (8 files) restyled from `globals.css`.

## Styling policy (owner decision)

| Use | When |
| --- | --- |
| **Tailwind utilities** | layout and composition in feature/page code: flex/grid, gap, padding/margin from the spacing scale, responsive variants, `sr-only`. Tailwind's theme is mapped to our tokens, so `bg-surface`, `text-ink`, `gap-page` exist and raw palette classes (`bg-gray-800`, `text-[#…]`, `p-[13px]`) are not allowed. |
| **`<Name>.module.css`** | a component's own design: its surfaces, states (hover/focus/active/disabled), animation, variants, pseudo-elements, anything with more than a handful of utilities or any selector logic. Values only through `var(--token)`. |
| **`globals.css`** | only: Tailwind import + `@theme` mapping, reset/base, the generated token file, `html` attributes (`data-theme`, `data-palette`, `data-zoom`, `data-text`, `dir`). Target < 300 lines. |
| **inline `style`** | only for runtime values (computed width, chart coordinates) and then via a custom property: `style={{ '--w': pct }}` + CSS `width: var(--w)`. |

Review existing Tailwind usage against this table in Phase 8 slices ("have a second look"): long utility strings that
describe a component's look move to its module; arbitrary values (`[...]`) become tokens; duplicated class strings
become a component or a `cva`-style variant map (only add `class-variance-authority` if more than a few components
need variants — otherwise a small local `variants` object).

## Deliverables — `frontend/core/theme/`

| File | Contents |
| --- | --- |
| `tokens/color.ts` | the palettes: `linear` dark + light, the others under `data-palette`, `custom` keys (`accent`, `accent_deep`, … as in `brandOf()`), series 1–8, semantic aliases (`ink`, `surface`, `line`, `title`, `good`, `bad`, `accent`) |
| `tokens/space.ts`, `radius.ts`, `shadow.ts`, `font.ts`, `motion.ts`, `zIndex.ts`, `breakpoints.ts` | scales, including the `clamp()` page frame values and springs from the root `CLAUDE.md` |
| `theme.ts` | `export const theme = { color, space, … } as const` + `type Theme` |
| `build-tokens.ts` | script (run in `prebuild`/`predev` and in CI check mode) that writes `core/theme/tokens.css` (`:root`, `[data-theme=light]`, `[data-palette=…]`) and the Tailwind `@theme` block. Output is committed and checked for drift. |
| `cssVar.ts` | `cssVar('color.accent')` typed helper for the rare TS need (charts) |
| `brand.ts` | `brandOf()` moved from `app/layout.tsx`, typed against `tokens/color.ts` |
| `README.md` | how to change a colour/spacing, the styling policy table |

### How to extract without changing the look
1. Parse the current `:root`, `@theme`, `[data-theme]`, `[data-palette]` blocks into `tokens/*` — same names, same
   values (keep `--ff-*` names so the 61 module files keep working).
2. Generate `tokens.css`; replace those blocks in `globals.css` with `@import './tokens.css'` (path under `core/theme`).
   **Token parity test** (`core/theme/tokens.parity.test.ts`): parse the original `:root`, `[data-theme]` and `[data-palette]` blocks (kept as `core/theme/__fixtures__/globals.original.css` from the baseline commit) and assert every custom property exists in the generated `tokens.css` with the identical value.
3. Move each **feature section** of `globals.css` (the commented blocks: chat, nav rail, ResultChart, Arabic, voice,
   sidebar, login, personalisation …) into the module CSS of the component that owns it. Global class names used by
   many components (`.ff-topbar-glass`, `.ff-accent-pink`, …) become either a `components/ui` component or a small
   `core/theme/utilities.css` — listed and justified in the README. One section per commit, smoke suite per commit.
4. Hex colours in TSX (310) and inline styles (558) are replaced in Phase 8 per slice; add a lint rule now that
   blocks new ones (Phase 10 makes it an error).

## Acceptance
- [ ] `theme.ts` is the only place a design value is defined; `tokens.css` is generated and drift-checked in CI.
- [ ] `globals.css` < 300 lines.
- [ ] The token parity test passes (every original custom property present with the same value, for the light, dark and each palette block, including the `custom` brand keys). No screenshots.
- [ ] `.claude/skills/frontier-design-system/SKILL.md` updated where it points at `globals.css` for tokens.
