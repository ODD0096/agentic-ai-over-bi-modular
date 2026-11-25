# `components/icons/` — Central Icon Registry

Centralized SVG asset registry and type-safe `<Icon />` component.

## Organization

```text
components/icons/
  ├── svg/          # Raw SVG asset files
  ├── registry.tsx  # IconName to SVG component mapping
  ├── Icon.tsx      # Configurable <Icon name="..." size="..." /> component
  ├── Icon.test.tsx # Unit tests
  └── index.ts      # Exports Icon, IconName, iconRegistry
```

## Usage

```tsx
import { Icon } from '@/components/icons';

// Decorative icon (aria-hidden by default)
<Icon name="search" size={16} className="text-secondary" />

// Accessible icon with label
<Icon name="close" size={16} label="Close dialog" onClick={onClose} />
```

## Rules

- No inline `<svg>` elements in feature screens. All icons must be registered in `components/icons/svg/` and mapped in `registry.tsx`.
- Charts and data visualizations remain in `components/charts/`.
- Legacy `frontend/common/icons/Icon.tsx` and `frontend/adapters/ui/icons.tsx` re-export from here.
