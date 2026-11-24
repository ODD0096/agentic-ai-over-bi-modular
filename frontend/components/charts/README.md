# `components/charts/` — Modular Token-Driven Charts

Modular chart library powered by Frontier Finance design tokens and CSS variables.

## Chart Components

Each chart resides in its own folder with a module CSS file and unit test:

| Chart           | Directory      | Description                                                      |
| :-------------- | :------------- | :--------------------------------------------------------------- |
| **LineChart**   | `LineChart/`   | Multi-series time-series and trends with nice tick scaling       |
| **BarChart**    | `BarChart/`    | Horizontal category and ranking bars                             |
| **ColumnChart** | `ColumnChart/` | Vertical columns with leader highlights                          |
| **Donut**       | `Donut/`       | Proportional share with centered total display                   |
| **PairedBars**  | `PairedBars/`  | Side-by-side comparison (actual vs prior/budget)                 |
| **Radar**       | `Radar/`       | Multi-category share spider chart (3 to 8 vertices)              |
| **RankedList**  | `RankedList/`  | Ranked item leaderboards with badge counters and progress tracks |
| **Waterfall**   | `Waterfall/`   | Step-by-step start, delta, and end balance changes               |
| **Sparkline**   | `Sparkline/`   | Compact inline SVG trend lines with start/end dots               |

## Shared Utilities (`shared/`)

- `palette.ts`: Reads theme series variables `--ff-series-1...8` via `cssVar` with negative/positive tokens.
- `scales.ts`: `niceTicks`, `num`, `clamp`.
- `axis.ts`: Compact currency/number/percentage formatting (`fmt`, `axisLabels`).
- `legend.tsx`: Reusable chart legend with dashed and banded indicators.
- `HoverTip.tsx`: Floating hover tooltip positioning.

## Hard Rules

1. **RTL Arabic Geometry**: Charts MUST always maintain left-to-right geometry (`dir="ltr"`) on Arabic pages, as specified in the product hard rules.
2. **Negative Values**: Negative marks and metrics must always display using the bad/negative tone (`NEGATIVE_COLOR` / `--ff-bad-fill`).
3. **No Inline Styling**: Grid lines and series strokes read theme CSS variables (`--ff-chart-axis`, `--ff-chart-grid`).
