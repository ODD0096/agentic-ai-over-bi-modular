# ADR-0001 — One product catalogue, status derived from code

**Date:** 18 Nov 2026 · **Status:** accepted · **Outline:** §2, §2.10, Appendix A §A, acceptance criterion 1

## Context
The master outline fixes nine business modules and 52 features (the module map). The repository already has a
module registry (`modules/_platform/registry.py`) whose folders name the features they implement in `module.yaml` (`implements:`), but no
place that lists all 52 features, and no status per feature.

## Decision
- `modules/_platform/catalogue.yaml` lists the nine modules and 52 features with stable ids
  (`<module_id>.<feature_id>`), the feature code and the domain name, parsed 1:1 from
  the Frontier Finance module map (Frontier-Finance repo). `budgeting_fpa` keeps its legacy id.
- `modules/_platform/catalogue.py` validates the counts and uniqueness, and **derives** each feature's status:
  `PARTIAL` when a module folder cites the label, else `CATALOGUED`. No status is written by hand;
  `VERIFIED_RUNNING` needs an executed acceptance test and is never derived from the presence of code.
- The existing `registry.catalog()` gains a `product` key (additive; `functions` and `modules` unchanged), so the
  dashboard engine and Admin read it through the endpoints they already call.

## Rejected
- A database table: the catalogue is product definition, versioned with code like `module.yaml`; per-organisation
  entitlements stay in the existing Admin → Modules settings.
- Moving module folders to the outline's target tree (§19.1): the outline forbids a big-bang move.

## Rollback
Revert the commit; `registry.catalog()` returns to its previous shape. No data or migration involved.
