# Phase 5 — Theming and styling (shadcn/ui on the existing design, untouched)

> **Hard constraint (owner decision, 24 Nov 2026): the current design stays exactly as it is, literally.**
> Do **not** change, rename, re-value, move, split or "clean up" any existing design token or any existing CSS. Not `--ff-*`, not the `@theme` block, not the
> `[data-theme]` / `[data-palette]` blocks, not the feature sections of `app/globals.css`, not the 61 `.module.css` files. Everything below is **additive**.
> If a step would change an existing token value or an existing rule, do not do it; ask.

**Goal:** make the shadcn/ui components look exactly like today's components by pointing them at the tokens that already exist, and make
restyling possible through variables, without altering any existing styling. No theme framework, no generator, no TypeScript theme object, no MUI.

## Today (stays as is)
- `app/globals.css`, 4,040 lines: Tailwind import, `@theme`, `@layer base`, dark/light (`data-theme`), palettes (`data-palette`, incl. `custom`
  set from the organisation's brand in `app/layout.tsx` `brandOf()`), ~296 custom properties (`--ff-*`, `--ff-series-1…8`, `--ff-page-*`,
  `--ios-spring`, `--ff-liquid*` …), and the feature styles (chat, nav rail, ResultChart, Arabic layer, personalisation, voice, sidebar, login …).
- 61 `.module.css` files, Tailwind classes in ~100 files, `@nvidia/foundations-react-core` components restyled from `globals.css`.
- These remain the single source of truth for the look. They are **not** extracted, regenerated or relocated in this refactor.

## The mechanism: shadcn's semantic variables as aliases of the existing tokens

shadcn components use semantic variables (`--background`, `--primary`, `--card`, `--border`, `--ring`, `--radius` …) through Tailwind utilities
(`bg-card`, `text-muted-foreground`). We add **one new file** that defines those variables **as aliases of existing tokens**, so a shadcn component
resolves to exactly today's colours, radii, shadows and fonts:

```css
/* core/theme/shadcn.css (new, additive; imported once from app/globals.css; defines NO new design value) */
:root, [data-theme='dark'], [data-theme='light'] {
  --background: var(--ff-bg);          /* each name points at the token the current UI already uses */
  --foreground: var(--ff-ink);
  --card: var(--ff-card);
  --primary: var(--ff-ink);            /* "the main action button is ink" (root CLAUDE.md) */
  --brand: var(--ff-accent);           /* our one accent colour; shadcn's own --accent is a hover surface and maps to a neutral token */
  --border: var(--ff-line);
  --radius: var(--ff-radius);
  --chart-1: var(--ff-series-1); …
}
@theme inline { --color-background: var(--background); --color-card: var(--card); … }   /* maps the aliases to Tailwind utilities */
```

- The right-hand sides must be **existing tokens** (look them up in `globals.css`; if the current UI uses a literal value with no token, reference the same
  literal in the alias, still without editing the original). Dark mode, palettes and the organisation's `custom` brand then work automatically, because the
  aliases follow the tokens they point at.
- `brandOf()` and its inline `<html style>` overrides stay unchanged.
- Charts keep reading their palette as they do today; a `cssVar('--ff-series-1')` helper may be added for new code only.
- To restyle later, change the **existing tokens** (or the alias target); no component edit is needed. That is the whole "theming mechanism".

## Styling policy

| Use | When |
| --- | --- |
| **Existing Tailwind usage and existing CSS** | untouched. Do not rewrite working screens to "tidy" them |
| **Tailwind utilities with the alias colours** (`bg-card`, `rounded-lg`) | in **new** shadcn components and in files a Phase 8 slice migrates anyway. No raw palette classes, no arbitrary values (`bg-[#fff]`) |
| **`cva` variants** | a shadcn component's variants and sizes (`buttonVariants`) |
| **`<Name>.module.css`** | a new component's bespoke design that utilities express badly (glass surface, liquid-motion spring), taking its values from the existing tokens |
| **inline `style`** | only a runtime value passed as a CSS variable |

Owner's "have a second look" at Tailwind: done per slice in Phase 8 for the files that slice migrates, never as a sweep, and only toward the same rendered result.

## shadcn setup

- Tooling files (**Claude adds these**; Gemini does not touch `package.json` for them): `components.json`, `core/utils/cn.ts`, dependencies
  `class-variance-authority`, `clsx`, `tailwind-merge`, `radix-ui`, `tw-animate-css`. Not added: `lucide-react` (icons stay in our own set).
- Components are **copied into the repo** (`npx shadcn@latest add button …`), then moved into their folder (Phase 6 convention) and **restyled so they render
  exactly like the component they replace**: same sizes, padding, radii, colours, focus ring, hover and motion. The shadcn defaults are a starting point, never the
  target. Compare against the existing component's CSS (and its states) in the code, not by eye.
- `npx shadcn@latest init` must **not** be run: it rewrites `globals.css`. Add the alias import by hand.

## Deliverables — `frontend/core/theme/`

| File | Contents |
| --- | --- |
| `shadcn.css` | the alias variables and the `@theme inline` mapping above; no new design value |
| `cssVar.ts` | optional helper for new TypeScript readers |
| `tokens.guard.test.ts` | the look-preservation guard (below) |
| `README.md` | how the aliases map to the existing tokens, the hard constraint, how to restyle |

### Guarding the look without screenshots
1. Keep the **baseline** `app/globals.css` as `core/theme/__fixtures__/globals.baseline.css` (from the baseline commit `f292574`).
2. `tokens.guard.test.ts` parses the current `app/globals.css` and the fixture and asserts: every custom property declared in the baseline is still declared with the
   identical value, in the same selector context (`:root`, `[data-theme=…]`, `[data-palette=…]`, `@theme`). The only permitted difference is the added `@import` of `shadcn.css`.
3. A second assertion: every alias in `shadcn.css` points at a variable (or literal) that exists in the baseline.
4. Phase 8 slices that move a component's CSS out of `globals.css` do so one section at a time, and extend the guard's allow-list explicitly for that section.

## Acceptance
- [ ] `git diff f292574 -- frontend/app/globals.css` shows only the `@import` of `shadcn.css` (plus any section a Phase 8 slice is explicitly migrating).
- [ ] The guard test passes: no existing token changed, renamed or removed.
- [ ] A shadcn Button, Card, Input, Dialog, Popover, Tooltip, Tabs, Select, Table, Badge, Skeleton and Toast render with the same tokens, sizes and states as the
      components they replace (checked against the existing CSS in a component test asserting the resolved class/variable usage, not a screenshot).
- [ ] No generator, no TypeScript theme object, no `@mui/*`, no `shadcn init`.
- [ ] `.claude/skills/frontier-design-system/SKILL.md` is not edited except to add a line pointing at `shadcn.css`.

## Known collisions (found when merging Phase 5, 24 Nov 2026)

Three Tailwind colour names are defined **both** by the original `@theme` in `globals.css` and by `core/theme/shadcn.css`: `--color-secondary`,
`--color-foreground` and `--color-brand`. Because the original `@theme` comes later, **the original definition wins** (verified in the built CSS:
`.text-secondary{color:var(--color-secondary)}`), so the 230 existing `text-secondary` usages are unchanged. The consequence for new code:

- In a shadcn component, **do not use `bg-secondary`, `text-secondary` or `text-foreground`/`bg-brand` expecting the shadcn meaning.** Today `secondary` is the
  *grey text colour* of the existing UI (`#8a8f98` / `#6b6f76`), not a surface. Use `bg-muted`, `bg-card`, `bg-primary` and the other non-colliding aliases,
  or add a new, non-colliding alias name in `shadcn.css` rather than touching the existing token.
- Never "fix" this by editing the original `--color-*` values.
