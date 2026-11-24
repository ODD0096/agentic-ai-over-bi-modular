"""The FP&A calculation engine (DESIGN §5, ADR-FPA-006): pure Python with numpy/scipy, no I/O, no LLM.

Modules (imported directly, so importing the package stays free of numpy/scipy and of any one module's errors):

- ``statements``  three statements, workforce roll-forward, eliminations, checks, hashes (``run``)
- ``scenario``    deltas, immutable branches, preview with constraints, compare/rank
- ``sensitivity`` one-way tornado, two-way grid, stress
- ``montecarlo``  seeded simulation with a Gaussian copula
- ``optimize``    liquidity levers with scipy HiGHS, verified by an engine re-run
- ``formula``     safe typed formula language compiled to a DAG
- ``budget``      spreading, targets, availability, commitments, variance bridges
"""
