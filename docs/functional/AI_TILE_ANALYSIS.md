# ✦ Analyse — the AI analysis of a dashboard tile — functional description

For everyone who reads a dashboard. Technical evidence: `docs/architecture/IMPLEMENTATION_LEDGER.md`.

## 1. What it is for

Every dashboard card has a ✦ Analyse button. It opens the card large with a headline, **AI Insights** (numbered findings
with their severity) and **Recommended actions** per function, written by the module's tile analyst agent from the
card's own figures.

## 2. Controls

- **Every figure is checked** against the card's rows and evidence. A figure that is not there is flagged "Not in the
  data"; an analysis with such a figure is never marked for sign-off.
- **Current figures only.** An analysis is saved with a fingerprint of the figures it was written on. When the figures
  change (a daily load, a late posting), the next opening writes it again. Only the FP&A cockpit pop-up, which shows
  saved analyses without writing new ones, can show an older one, marked "Out of date".
- The daily AI refresh writes the analyses of the cards on the dashboard grid in advance; the detail cards that open
  from a headline figure are written when someone opens them.

## 3. Driver analysis cards

A driver analysis card (e.g. *Driver analysis · EBITDA*) holds, per driver, its strongest correlation with the metric
in four windows (6, 12, 24 months and all months, at the best lag of 0–2 months, with a 5% t-test) and the driver
model's sensitivity. The analysis reads every row with the driver's name, the window, the lag and the test result, and
leads with the 12-month window the chart opens on.

## Release notes

### Driver analysis reads named drivers; out-of-date analyses rewritten on open — 26 Nov 2026 — *in review*

- Before: *Driver analysis · EBITDA* showed an analysis of an earlier load with correlations flagged "Not in the data"
  (0.90, 0.88, -0.89), and even a fresh one said "the tile does not name the drivers" and quoted 6-month figures
  (0.91) while the chart showed 12 months (+0.75).
- Now: the analysis names each driver and window ("Upstream production … +0.75 at 2 months ahead over 12 months"),
  and an analysis whose figures changed is written again when the card is opened instead of shown out of date.
