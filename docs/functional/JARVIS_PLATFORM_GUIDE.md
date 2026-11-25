# Jarvis platform guide

## Open a view

Select **Jarvis** in the platform header. Type the view you want, or use **Dictate** where speech recognition is available. Submit the request and the platform opens the matching view. Jarvis stays available while you work.

- **Show all dashboards** opens the dashboard gallery. You can also ask for a dashboard by name.
- **Show performance for Upstream** opens Performance & Variance with the requested entity if the dashboard offers that filter.
- **Show YTD** updates the period on the current dashboard and keeps its other filters.
- **Open Workspaces** opens your workspace list. You can also ask for an accessible workspace by name.

Jarvis uses the signed-in user's dashboard and workspace lists. The page it opens handles the data, access checks and business controls. Close Jarvis with **Escape** or the close button.

Jarvis recognizes view names and supported filter values in English. For a monthly FP&A cockpit view, a named month works when it matches the dashboard's current data month. An unrecognized request leaves the current page in place and offers a link to the Chief of Staff. Forecasts, simulations, and approvals still use their existing platform surfaces.

## Release notes

### 25 November 2026 | In review

Added header access, direct navigation to available dashboards and workspaces, and dashboard filter follow-ups. This is a platform navigation slice related to M9. See the [implementation ledger](../architecture/IMPLEMENTATION_LEDGER.md) for verification.
