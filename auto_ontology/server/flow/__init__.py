"""Admin → Data Operations → Data & AI Flow Explorer: a tenant-scoped read model over the platform's own records.

Nothing here is a second source of truth. Each node and edge is read, per request, from the record that owns it —
``data_pipeline_run`` (business ETL), the metric registry and the organisation's binding, the product catalogue, the
agent registry and the Chief of Staff's runs, the capability ledger — and carries the class of evidence behind it
(observed, declared, derived, proposed, not verified). Docs: docs/verification/flow-explorer/.
"""
