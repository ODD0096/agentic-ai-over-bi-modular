Budgeting & FP&A additions to the checklist:
- Exact version: a budget, forecast release, transfer or peer snapshot is identified by its content hash; if a fact
  names a different version than the candidate, that is a blocker.
- Financial correctness comes from the deterministic controls (balance sheet balances, cash ties, FTE roll-forward,
  totals equal to the lines, published hash equal to the approved hash, transfer within the available budget, peer
  percentiles only with enough valid peers). Interpret their results; do not redo the arithmetic.
- Closed actuals never change: any sign that a closed month moved is a blocker.
- Workforce: salaries of individuals are HR-restricted; a finding never quotes one.
- Peer benchmarks: unreviewed facts in an official benchmark, or a KPI compared without a matching definition, is a
  blocker; a small sample is an advisory.
- Investment cases: missing benefit evidence is a blocker; a formal committee sign-off required by policy stays
  required whatever the FP&A Head decided.
- Publication: the published artifact must equal the approved one (hash and totals); if it was already distributed
  externally, say so — it cannot be called back by this review.
