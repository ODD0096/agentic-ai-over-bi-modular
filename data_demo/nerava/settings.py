"""Configuration, runtime paths and the tenant guard for the NEG-DEMO namespace."""

from __future__ import annotations

import json
import os
import shutil
from dataclasses import dataclass, field
from datetime import date
from functools import lru_cache
from pathlib import Path
from typing import Any

import yaml

NAMESPACE = "NEG-DEMO"
GENERATOR_VERSION = "1.0.0"
SCHEMA_VERSION = "1"
PKG_DIR = Path(__file__).resolve().parent
CONFIG_DIR = PKG_DIR / "config"
DEFAULT_RUNTIME = PKG_DIR / "runtime"
TENANT_MARKER = ".neg-demo-tenant"


@lru_cache(maxsize=None)
def load_yaml(name: str) -> Any:
    with open(CONFIG_DIR / name, encoding="utf-8") as fh:
        return yaml.safe_load(fh)


def company() -> dict[str, Any]:
    return load_yaml("company.yaml")


def sources() -> dict[str, dict[str, Any]]:
    return load_yaml("sources.yaml")["sources"]


def contract(source_id: str) -> dict[str, Any]:
    return load_yaml(f"data_contracts/{source_id}.yaml")


@dataclass(frozen=True)
class Params:
    profile: str = "tiny"
    seed: int = 20261113
    as_of: date = date(2026, 11, 13)
    runtime: Path = DEFAULT_RUNTIME
    prof: dict[str, Any] = field(default_factory=dict)

    @property
    def root(self) -> Path:
        return self.runtime / NAMESPACE / self.profile

    def path(self, rel: str) -> Path:
        return self.root / rel

    @property
    def history_start(self) -> date:
        return date.fromisoformat(self.prof["history_start"])

    def key(self) -> dict[str, Any]:
        return {"namespace": NAMESPACE, "profile": self.profile, "seed": self.seed,
                "as_of": self.as_of.isoformat(), "generator_version": GENERATOR_VERSION}


def make_params(profile: str = "tiny", seed: int | None = None, as_of: str | None = None,
                runtime: str | Path | None = None) -> Params:
    cfg = load_yaml("profiles.yaml")
    if profile not in cfg["profiles"]:
        raise SystemExit(f"unknown profile {profile!r}; choose one of {sorted(cfg['profiles'])}")
    rt = Path(runtime or os.environ.get("NERAVA_RUNTIME") or DEFAULT_RUNTIME).resolve()
    return Params(profile=profile, seed=int(seed or cfg["defaults"]["seed"]),
                  as_of=date.fromisoformat(as_of or cfg["defaults"]["as_of"]), runtime=rt,
                  prof=dict(cfg["profiles"][profile]))


def ensure_tenant_root(p: Params) -> Path:
    """Create the tenant root and its marker. Refuses to adopt a non-empty directory without the marker."""
    root = p.root
    if root.exists() and any(root.iterdir()) and not (root / TENANT_MARKER).exists():
        raise SystemExit(f"refusing to write into {root}: it exists without the {NAMESPACE} marker")
    root.mkdir(parents=True, exist_ok=True)
    marker = root / TENANT_MARKER
    if not marker.exists():
        marker.write_text(json.dumps({"namespace": NAMESPACE, "profile": p.profile}) + "\n")
    return root


def guarded_reset(p: Params, tenant: str, confirm: bool) -> Path:
    """Delete one NEG-DEMO profile runtime. Every check must pass or nothing is touched."""
    if tenant != NAMESPACE:
        raise SystemExit(f"reset refused: tenant {tenant!r} is not {NAMESPACE}")
    if not confirm:
        raise SystemExit("reset refused: pass --confirm-demo-only")
    root = p.root.resolve()
    expected_parent = (p.runtime / NAMESPACE).resolve()
    if root.parent != expected_parent or root.name != p.profile:
        raise SystemExit(f"reset refused: {root} is not a {NAMESPACE} profile directory")
    if not root.exists():
        return root
    marker = root / TENANT_MARKER
    if not marker.exists():
        raise SystemExit(f"reset refused: {root} has no {TENANT_MARKER} marker")
    data = json.loads(marker.read_text())
    if data.get("namespace") != NAMESPACE or data.get("profile") != p.profile:
        raise SystemExit(f"reset refused: marker in {root} does not name {NAMESPACE}/{p.profile}")
    shutil.rmtree(root)
    return root
