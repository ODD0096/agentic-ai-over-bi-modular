# ADR-0003 — Visual baselines with a reviewed manifest

**Date:** 18 Nov 2026 · **Status:** accepted · **Outline:** design-system enforcement (screenshots at desktop, laptop and
mobile; baselines never silently updated)

## Context
The e2e suite took screenshots (`screenshot: 'on'`, and evidence images under `docs/verification/`), but nothing
compared them with an approved image: a visual regression passed every test. Playwright's `toHaveScreenshot` gives the
comparison, but its own update flag (`--update-snapshots`) rewrites a baseline without anyone looking at it.

## Decision
- **Comparison.** `toHaveScreenshot` in the specs, configured in `e2e/playwright.config.ts`: animations off, caret
  hidden, CSS pixels, `maxDiffPixelRatio: 0.002` (anti-aliasing only). Baselines live in
  `e2e/tests/__screenshots__/<spec>/<name>-<platform>.png`; a baseline is per platform, because font rendering differs.
- **No writing as a side effect.** `updateSnapshots: 'none'`: a run never writes a baseline; a missing one fails.
  Baselines are written only by `npm run visual:update` (in `e2e/`).
- **A reviewed manifest.** `docs/design/references/manifest.yaml` lists every baseline with its route, element,
  viewport, test, design reference, sha256, reviewer, day and reason. `dev_tools/visual_baselines.py check` (run by
  `dev_tools/tests/test_visual_baselines.py`, and `npm run visual:check`) fails when a baseline has no entry, an entry
  has no baseline, an image's hash differs from the reviewed one, or the review is missing. After looking at a new
  image a person records it with `python -m dev_tools.visual_baselines approve <id> --by … --reason …`.
- **Deterministic captures.** A baseline shows a state that fits its scroll box, with the pointer moved away (no hover),
  in the light theme (`ff_theme` cookie; otherwise the theme follows the organisation's brand in the database).
- **Live content is made transparent, not masked** (`e2e/tests/visual-surfaces.spec.ts`). Each surface names its
  figures, counts and chart bodies; their text and graphics are not drawn but keep their place, and the Work badge is
  hidden. Playwright's `mask` was rejected: masks are painted over everything (at 390 px they covered the fixed bottom
  nav) and their size follows the data (a new count changed the mask's width). A digit-in-text rule was rejected too:
  it also hid fixed labels such as "Stage 2 share" and "3M".

## Evidence (18 Nov 2026)
- The three catalogue baselines (1440×900, 1280×760, 390×844) were inspected and approved; two runs against them passed.
- A deliberate change (the "Partly built" pills recoloured) failed: 7 222 pixels, ratio 0.02; the diff showed only the
  six pills.
- Overwriting a reviewed baseline, and adding an unlisted one, both made `check` fail.

- Surfaces (18 Nov 2026): All Dashboards, the ECL narrator dashboard (`/dashboards/credit-risk`) and Admin → Overview,
  each with the top bar and nav rail, at 1440×900, 1280×760 and 390×844 — nine baselines, inspected and approved; two
  runs passed. A different KPI figure still passed; the ✦ Analyse buttons recoloured failed (8 921 pixels, ratio 0.01;
  the diff showed only the seven buttons).

## Consequences
- A visual change to a covered screen fails the e2e run until someone looks at it and approves the new image; the
  approval is in the commit, with the reviewer's name and reason.
- Baselines exist for `darwin` only. A run on Linux (CI) needs its own reviewed baselines first.
- Covered: the catalogue, the shell, All Dashboards, the ECL narrator dashboard and Admin → Overview. Not covered:
  Home (almost all of it is live: brief, insights, tasks), pop-ups, the other dashboards and Admin pages.
- The data is the shared development database. A data change that changes layout (a dashboard row more or less, a
  longer card) fails the comparison; that is a real visual change, approved like any other.
- Baselines are taken against the worktree stack, which shares Postgres with the main stack: run it only while that
  database has room (about 60–90 connections for the test backend), and stop it afterwards.

## Rejected
- Approving with Playwright's flag alone: it leaves no record that anyone looked at the image.
- A pixel tolerance large enough to absorb hover or scroll differences: it would also absorb real regressions.
