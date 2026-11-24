"""The Widget Registry, Widget Library and placement contract (Step 02; docs/widgets/WIDGET_REGISTRY_CONTRACT.md).

A widget is a governed, versioned analytic unit: a *definition* (logical id + immutable revisions) whose figures come
from an allowlisted provider (the metric registry, the FP&A finance views, approved forecast runs), a person's
*instance* of it (validated filters only), a *placement* on a host (a dashboard of their own, later a Project or
Task reference) and a server-evaluated *result* with its status, value class, cutoff, versions and evidence.

Widgets read; they never write finance data, never run free SQL and never take the tenant from the request body.
"""
