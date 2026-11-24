"""Peer benchmarking for the Budgeting & FP&A module (spec D5, K, M5; ADR-FPA-008, -012).

* :mod:`.sec` - SEC EDGAR adapter (ticker map, XBRL companyfacts), fair access.
* :mod:`.catalog` - the KPI catalogue as data (10 core KPIs, canonical concepts, sectors).
* :mod:`.normalize` - annual 10-K facts per fiscal year, vintages, signs, currency.
* :mod:`.compute` - deterministic KPIs (N/A, never 0), peer statistics, own vs peers.
* :mod:`.synthetic` - the separate, clearly labelled synthetic peer set.
* :mod:`.build_fixtures` - fetch the real baskets once and write the fixtures.

Real SEC facts are extracted, not reviewed, until a person reviews them in the app;
synthetic peers are fictional and labelled. The two are never mixed. Importing this
package performs no network request.
"""
