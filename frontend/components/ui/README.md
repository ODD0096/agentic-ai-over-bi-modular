# `components/ui/` — Generic UI Components

Design-system primitives and shadcn/ui components adapting directly to Frontier Finance's visual tokens and conventions.

## 4-File Component Convention

Every generic UI component lives in its own dedicated directory and contains strictly 4 files:

```text
components/ui/<Name>/
  ├── <Name>.tsx         # Typed functional component, forwardRef, no data fetching, no t() hardcoding
  ├── <Name>.module.css  # Component-specific styles reading CSS variables/tokens
  ├── <Name>.test.tsx    # Vitest + RTL tests (render, variants, accessibility, disabled, events)
  └── index.ts           # Clean named exports: export * from './<Name>';
```

## Rules

1. **No Root Barrel File**: Do NOT create a monolithic `components/ui/index.ts` re-exporting everything. Components are imported directly:
    ```ts
    import { Button } from '@/components/ui/Button';
    import { Card } from '@/components/ui/Card';
    ```
2. **Tokens Only**: Use semantic Tailwind classes (`bg-card`, `text-foreground`, `border-border`) or CSS module rules referencing `var(--ff-*)` / `var(--background)`. Never use raw hex colors or arbitrary pixel values.
3. **No Business Logic**: Components in `components/ui` are purely presentational and generic. Feature-specific modals, forms, and data logic belong in `features/<domain>`.
4. **Backward Compatibility**: Legacy `frontend/common/*` imports re-export from this directory until full migration in Phase 10.
