# `components/layout/` — App Shell & Layout Primitives

The core structural framing and navigation components for Frontier Finance.

## Components

- **`NavRail`**: Collapsible left navigation bar with pinned icons, links, and quick workspace navigation.
- **`AppTopBar`**: Glass top bar across `/home` and `/dashboards/*` housing page breadcrumbs, search, and user menu.
- **`UserMenu`**: Glass profile panel with account switch, theme toggle (Dark / Light), zoom, and language selector.
- **`LanguageToggle`**: Switcher for Arabic / English interface modes.
- **`Breadcrumbs`**: Route hierarchy indicators with accessible navigation landmarks.
- **`SidePanel`**: Sliding contextual drawer with glass backdrop.
- **`BackPanelLayout`**: Master-detail dual-pane layout frame.

## Hard Rules

- **One Page Frame**: Every screen under the top bar aligns to `--ff-page-top` and `--ff-page-x` inside `--ff-page-max`.
- **Frosted Glass Ground**: Top bar and nav rail share the single continuous frosted glass ground (`.ff-topbar-glass`).
- Legacy `frontend/common/*` layout files re-export from this directory.
