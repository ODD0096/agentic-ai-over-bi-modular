"""Scenario Simulation Engine (Frontier Finance spec 01): a governed façade over the existing FP&A engines.

The arithmetic stays in ``modules/budgeting_fpa/engine`` (statements, scenario, sensitivity, montecarlo). This package
adds what the spec asks around it: an immutable, explicitly chosen baseline (``baseline.py``), unit-aware driver
bindings and temporal profiles (``drivers.py``), immutable scenario revisions and runs with their hashes, the entity
scope on every read and write, the Work-ledger audit and the widget providers (``service.py``, ``providers.py``).
Docs: ``docs/scenario/SCENARIO_ENGINE_CONTRACT.md``.
"""
