"""Decision Optimization Engine (spec 02): governed liquidity decisions on a pinned simulation baseline.

The arithmetic is the existing kernel's (``modules/budgeting_fpa/engine/optimize.py``) and the three-statement
engine's; this package adds the governance: an explicit problem contract, approved lever eligibility, immutable
problem revisions and runs, independent verification, alternatives, evidence, audit and the hand-over of one
candidate to a person in Work. Docs: ``docs/optimization/OPTIMIZATION_ENGINE_CONTRACT.md``.
"""
