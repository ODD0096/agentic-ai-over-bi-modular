"""All modules of the platform, discovered from modules/<id>/module.yaml (folders starting with "_" are not modules).

The legacy modules that have not moved into a folder yet are still listed in
auto_ontology/server/packs/modules.yaml; the registry returns both, a folder winning over a legacy entry."""

from __future__ import annotations

import threading
from pathlib import Path
from typing import Any

import yaml

from .contract import ROOT, Module, load

LEGACY = ROOT.parent / "auto_ontology" / "server" / "packs" / "modules.yaml"
FUNCTIONS = Path(__file__).parent / "functions.yaml"
_lock = threading.Lock()
_cache: dict[str, Any] = {}


def _stamp() -> tuple:
    files = sorted(ROOT.glob("*/module.yaml")) + ([LEGACY] if LEGACY.exists() else [])
    return tuple((str(p), p.stat().st_mtime) for p in files)


def modules() -> dict[str, Module]:
    """Every module folder, loaded and checked (cached until a module.yaml changes)."""
    with _lock:
        stamp = _stamp()
        if _cache.get("stamp") != stamp:
            found = {}
            for p in sorted(ROOT.iterdir()):
                if p.is_dir() and not p.name.startswith("_") and (p / "module.yaml").exists():
                    m = load(p)
                    found[m.id] = m
            _cache.update(stamp=stamp, modules=found)
        return _cache["modules"]


def get(module_id: str) -> Module | None:
    return modules().get(module_id)


def functions() -> list[dict[str, str]]:
    return (yaml.safe_load(FUNCTIONS.read_text()) or {}).get("functions", [])


def catalog() -> dict[str, Any]:
    """The shape the engine and the admin read: functions, and every module (folder or legacy) with its summary."""
    legacy = (yaml.safe_load(LEGACY.read_text()) or {}).get("modules", []) if LEGACY.exists() else []
    folders = modules()
    out = [folders[m["id"]].summary() | {"folder": True} if m["id"] in folders else m | {"folder": False} for m in legacy]
    out += [m.summary() | {"folder": True} for mid, m in folders.items() if mid not in {x["id"] for x in legacy}]
    from .catalogue import catalogue  # noqa: PLC0415  (catalogue reads the registry)

    return {"functions": functions(), "modules": out, "product": catalogue()}
