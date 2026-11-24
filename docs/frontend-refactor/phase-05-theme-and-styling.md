# Phase 5 — Theming and styling (shadcn/ui approach)

**Goal:** keep today's look exactly, but make restyling a one-file job: every colour, radius, font and shadow is a CSS variable in
**one theme file**, and the UI components (shadcn/ui, restyled to this look) read only those variables. No theme framework, no generator,
no TypeScript theme object. (Owner decision, 24 Nov 2026: *no MUI-style `createTheme`; a simple mechanism; use shadcn and style it properly.*)

## Today
- `app/globals.css`, 4,040 lines: Tailwind import, `@theme`, `@layer base`, dark/light (`data-theme`), palettes (`data-palette`, incl. `custom`
  set from the organisation's brand in `app/layout.tsx` `brandOf()`), ~296 custom properties (`--ff-*`, `--ff-series-1…8`, `--ff-page-*`,
  `--ios-spring`, `--ff-liquid*` …), and **feature styles** (chat, nav rail, ResultChart, Arabic layer, personalisation, voice, sidebar, login …).
- 61 `.module.css` files, Tailwind classes in ~100 files, 558 inline `style={{}}`, 310 hex colours in TSX.
- `@nvidia/foundations-react-core` components (8 files) restyled from `globals.css`.

## The mechanism: shadcn's CSS-variable theme

shadcn/ui themes with **semantic CSS variables** that Tailwind 4 maps to utilities, so a component says `bg-card text-card-foreground` and the
look comes from the variables. To restyle the app, change the variables; no component or CSS module is edited.

```css
/* core/theme/theme.css: the one file a designer edits */
:root {                                   /* light */
  --radius: 0.875rem;
  --background: …;  --foreground: …;      /* page surface and text            (today: --ff-bg / ink) */
  --card: …;        --card-foreground: …;
  --popover: …;     --popover-foreground: …;
  --primary: …;     --primary-foreground: …;   /* the main action: ink          */
  --secondary: …;   --secondary-foreground: …;
  --muted: …;       --muted-foreground: …;
  --accent: …;      --accent-foreground: …;    /* shadcn's hover surface, NOT our yellow */
  --brand: …;       --brand-foreground: …;     /* our one accent colour (#F2DC3B), kept as its own token */
  --destructive: …; --good: …;
  --border: …;      --input: …;       --ring: …;
  --chart-1: …; … --chart-8: …;         /* today's --ff-series-1…8 */
  --font-sans: …;   --font-mono: …;     --font-arabic: …;
  --shadow-card: …; --shadow-pop: …;
}
[data-theme='dark'] { /* same variables */ }
[data-palette='…']  { /* organisation palettes override a few of them */ }
```

and in `app/globals.css` (small): `@import 'tailwindcss'; @import 'tw-animate-css'; @import '../core/theme/theme.css';`,
`@custom-variant dark (&:where([data-theme=dark], [data-theme=dark] *));` (already there) and an `@theme inline { --color-background: var(--background); … }`
block mapping every variable to a Tailwind colour, radius, shadow and font. Existing `--ff-*` names stay as aliases of the new variables
(`--ff-accent: var(--brand)`), so the 61 module files and every `var(--ff-…)` keep working until Phase 8 rewrites them.

- **Per-organisation brand** keeps working as today: `brandOf()` sets a few variables on `<html style>`; they override the defaults.
- **Charts** read variables with a tiny helper `cssVar('--chart-1')` (no theme object).
- **Dark/light/palette switching** only swaps the variable set.

## Styling policy

| Use | When |
| --- | --- |
| **Tailwind utilities** with the semantic colours (`bg-card`, `text-muted-foreground`, `rounded-lg`) | layout, composition and most component styling, as shadcn does. No raw palette classes, no arbitrary values (`bg-[#fff]`, `p-[13px]`) |
| **`cva` variants** | a component's variants and sizes (shadcn convention: `buttonVariants`) |
| **`<Name>.module.css`** | only a component's bespoke design that utilities express badly: glass surfaces, liquid-motion springs, pseudo-elements, keyframes. Values still come from the variables |
| **`globals.css`** | Tailwind import, theme import, `@theme inline` mapping, reset/base, `html` attributes. Target < 300 lines |
| **inline `style`** | only a runtime value passed as a CSS variable (`style={{ '--w': pct }}`) |

Review of existing Tailwind usage ("have a second look", owner): long utility strings that describe a component's look move into that component
(a shadcn-style `cva` or its module); duplicated class strings become a component.

## shadcn setup

- Tooling files (**Claude adds these**; Gemini does not touch `package.json` for them): `components.json` (aliases: `ui` → `@/components/ui`,
  `utils` → `@/core/utils/cn`, css → `app/globals.css`, empty `tailwind.config` for Tailwind 4, `rsc: true`), `core/utils/cn.ts`
  (`clsx` + `tailwind-merge`), dependencies `class-variance-authority`, `clsx`, `tailwind-merge`, `radix-ui`, `tw-animate-css`.
  Not added: `lucide-react` (icons stay in our own `components/icons`).
- Components are **copied into the repo** (`npx shadcn@latest add button …`, or copy the source), then **owned and restyled by us**. The CLI writes flat
  files (`components/ui/button.tsx`); move each into its folder (Phase 6 convention) and fix its imports.
- A shadcn component is only "done" when its variables, radii, shadows, focus ring, sizes and motion reproduce the current component's look.

## Deliverables — `frontend/core/theme/`

| File | Contents |
| --- | --- |
| `theme.css` | all variables above, light + dark + palettes; the single source of every design value |
| `brand.ts` | `brandOf()` moved from `app/layout.tsx`, mapping the organisation's stored palette onto the variables |
| `cssVar.ts` | `cssVar('--chart-1')` for the few TypeScript readers (charts) |
| `theme.parity.test.ts` | the look-preservation test (below) |
| `README.md` | how to change a colour, radius, font; the styling policy table |

### Preserving the look without screenshots
1. Extract the current `:root`, `@theme`, `[data-theme]`, `[data-palette]` blocks from `globals.css` into `theme.css` with the same values; add the
   shadcn semantic variables as new names defined *from* those values (`--primary: var(--ff-ink)`), and keep every old `--ff-*` name.
2. **Parity test** (`core/theme/theme.parity.test.ts`): keep the original blocks as `core/theme/__fixtures__/globals.original.css` (from the baseline commit),
   parse both, and assert every original custom property exists in the new theme with the identical resolved value (light, dark and each palette).
3. Move each **feature section** of `globals.css` (chat, nav rail, ResultChart, Arabic, voice, sidebar, login …) into the module CSS of the component
   that owns it, one section per commit; run the smoke suite after each. Global classes used by many components (`.ff-topbar-glass`,
   `.ff-accent-pink` …) become a component or a small `core/theme/utilities.css`, justified in the README.
4. Hex colours in TSX (310) and inline styles (558) are replaced per slice in Phase 8; a lint rule blocks new ones now (error in Phase 10).

## Acceptance
- [ ] `theme.css` is the only place a design value is defined; changing `--primary` or `--radius` there restyles every shadcn component (a test renders a component
      under two variable sets and asserts the resolved style differs).
- [ ] The parity test passes: every original custom property is present with the same value, for light, dark and each palette, including the `custom` brand keys.
- [ ] `globals.css` < 300 lines.
- [ ] shadcn tooling in place (`components.json`, `cn`, dependencies) and at least Button, Card, Input, Dialog, Popover, Tooltip, Tabs, Select, Table, Badge,
      Skeleton and Toast restyled to the current look (Phase 6 finishes the rest).
- [ ] No generator script, no TypeScript theme object, no `@mui/*`.
- [ ] `.claude/skills/frontier-design-system/SKILL.md` updated where it points at `globals.css` for tokens.
