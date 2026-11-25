# `components/motion/` — Liquid Motion & Page Transitions

Implements the liquid spring animation rules defined in the Frontier Finance design system.

## Components

- **`PageTransition`**: Next.js route transitions using native CSS view transitions and iOS-like spring easing (`--ff-liquid-soft`).
- **`PopupMotion`**: Ensures modals and dialogs grow out of the click coordinates on `--ff-liquid` and shrink back into position on close.
- **`RouteSkeleton`**: Smooth animated placeholder layout while route segments stream in.

## Hard Rules

- Motion must use the two official spring definitions: `--ff-liquid` (dialogs/presses) and `--ff-liquid-soft` (screens).
- Every modal must carry `role="dialog"` and be portalled to `<body>` to inherit liquid pop-up physics automatically.
