# `core/theme/` — shadcn/ui Theme Aliases

> [!IMPORTANT]
> **Hard constraint (owner decision, 24 Nov 2026): the current design stays exactly as it is, literally.**
> Do **not** change, rename, re-value, move, split or "clean up" any existing design token or any existing CSS.
> Not `--ff-*`, not the `@theme` block, not the `[data-theme]` / `[data-palette]` blocks, not the feature sections of `app/globals.css`,
> not the 61 `.module.css` files. Everything here is **additive**.

## How the Aliases Work

`shadcn.css` defines shadcn's semantic CSS variables as direct aliases pointing at the existing tokens in `app/globals.css`:

| shadcn Variable            | Frontier Finance Token             | Meaning                                |
| -------------------------- | ---------------------------------- | -------------------------------------- |
| `--background`             | `var(--ff-bg)`                     | App background                         |
| `--foreground`             | `var(--ff-fg)`                     | Default text / ink                     |
| `--card`                   | `var(--ff-surface)`                | Card surface                           |
| `--popover`                | `var(--ff-surface)`                | Popover / dropdown surface             |
| `--primary`                | `var(--ff-solid)`                  | Main action button (ink in light/dark) |
| `--primary-foreground`     | `var(--ff-on-solid)`               | Text on main action button             |
| `--secondary`              | `var(--ff-surface-2)`              | Raised surface / pill                  |
| `--muted`                  | `var(--ff-surface-2)`              | Muted surface                          |
| `--muted-foreground`       | `var(--ff-fg-muted)`               | Secondary / muted text                 |
| `--accent`                 | `var(--ff-hover-bg)`               | Hover / active item background         |
| `--brand`                  | `var(--ff-accent)`                 | The one accent colour                  |
| `--destructive`            | `var(--ff-bad-fill)`               | Negative / destructive action          |
| `--border`                 | `var(--ff-border)`                 | Hairline border                        |
| `--input`                  | `var(--ff-border)`                 | Input border                           |
| `--ring`                   | `var(--ff-accent)`                 | Focus ring                             |
| `--radius`                 | `14px`                             | Base radius                            |
| `--chart-1` to `--chart-8` | `--ff-series-1` to `--ff-series-8` | Data series colors                     |

Because the aliases point to `var(--ff-*)`, they automatically adapt when:

- Dark mode switches to light mode (`[data-theme='light']`)
- The active palette changes (`[data-palette='classic']`)
- An organisation uses a custom brand palette (`brandOf()` on `<html data-palette="custom">`)

Module dashboards use the module ID from the tenant dashboard catalog as their `data-module` attribute. Scope module-specific semantic overrides to that selector in `shadcn.css`. Dialogs, dropdowns, popovers and toasts from `components/ui` use the same scope when portaled.

## How to Restyle

To restyle components:

- Change the **existing tokens** in `globals.css` (or the alias target in `shadcn.css`).
- Components that already consume a semantic alias inherit its new value. Legacy components with literal colors still need a separate parity check before migration.

## Guarding the Look

`tokens.guard.test.ts` runs in Vitest and verifies:

1. Every token in `globals.baseline.css` is still declared with the identical value in `app/globals.css`.
2. Every alias in `shadcn.css` points to a token that actually exists in `app/globals.css`.
