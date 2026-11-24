"""The canonical product catalogue (catalogue.yaml): nine business modules and their 52 features, with each feature's
status derived from the code, not written down.

A feature is PARTIAL when at least one module folder implements its feature code (`implements:` in module.yaml) — code exists for
part of it; CATALOGUED when none does. VERIFIED_RUNNING, DESIGNED, BLOCKED and DEPRECATED are not derived here:
they need evidence (an executed acceptance test, a design record) this file does not have, so nothing claims them."""

from __future__ import annotations

from pathlib import Path
from typing import Any

import yaml

from .contract import ContractError
from .registry import modules

CATALOGUE = Path(__file__).parent / "catalogue.yaml"
STATUSES = (
    "CATALOGUED",
    "DESIGNED",
    "PARTIAL",
    "VERIFIED_RUNNING",
    "BLOCKED",
    "DEPRECATED",
)
MODULE_COUNT, FEATURE_COUNT = 9, 52


def _read() -> dict[str, Any]:
    return yaml.safe_load(CATALOGUE.read_text()) or {}


def validate(cat: dict[str, Any]) -> None:
    """Nine modules, 52 features, unique ids and feature codes."""
    mods = cat.get("modules") or []
    feats = [f for m in mods for f in m.get("features") or []]
    if len(mods) != MODULE_COUNT or len(feats) != FEATURE_COUNT:
        raise ContractError(
            f"catalogue: {len(mods)} modules and {len(feats)} features, expected 9 and 52"
        )
    ids = [m["id"] for m in mods] + [
        f"{m['id']}.{f['id']}" for m in mods for f in m["features"]
    ]
    labels = [f["code"] for f in feats]
    if len(set(ids)) != len(ids) or len(set(labels)) != len(labels):
        raise ContractError("catalogue: duplicate module, feature or feature code")


def _implementers() -> dict[str, list[str]]:
    """feature code (e.g. "01.02") -> the module folders citing it."""
    out: dict[str, list[str]] = {}
    for mid, m in modules().items():
        for ref in m.manifest.get("implements") or []:
            out.setdefault(str(ref).split()[0], []).append(mid)
    return out


def catalogue() -> dict[str, Any]:
    """The catalogue with every feature's derived status and the module folders that implement part of it."""
    cat = _read()
    validate(cat)
    impl = _implementers()
    out = []
    for m in cat["modules"]:
        feats = []
        for f in m["features"]:
            by = sorted(impl.get(f["code"], []))
            feats.append(
                {
                    **f,
                    "key": f"{m['id']}.{f['id']}",
                    "implemented_by": by,
                    "status": "PARTIAL" if by else "CATALOGUED",
                }
            )
        out.append({**m, "features": feats})
    return {"source": cat.get("source"), "statuses": list(STATUSES), "modules": out}
