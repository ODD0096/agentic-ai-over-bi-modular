"""Test doubles shared by the harness tests: synthetic tenants and a deterministic embedder.

The embedder is NOT a semantic model: it hashes word stems into a fixed-size vector so retrieval tests are
reproducible without a network. Quality is measured separately with the real embedder (``rag/golden.py``).
"""

from __future__ import annotations

import hashlib
import math
import re
from dataclasses import dataclass

from typing import TYPE_CHECKING

from auto_ontology.harness.contracts import ServerContext

if TYPE_CHECKING:
    from auto_ontology.harness.gateway import Gateway


@dataclass(frozen=True)
class FakeTenant:
    tenant_id: str
    catalog_database: str
    source_databases: tuple[str, ...] = ()

    def databases(self) -> list[str]:
        return [self.catalog_database, *self.source_databases]


ENERGY = FakeTenant("tenant_energy_test", "energy_wh", ("energy_src",))
BANK = FakeTenant("tenant_bank_test", "bank_wh")


def ctx(
    tenant: FakeTenant = ENERGY, user: str = "u-analyst", admin: bool = False
) -> ServerContext:
    return ServerContext(
        user_id=user,
        tenant_id=tenant.tenant_id,
        tenant=tenant,
        databases=tuple(tenant.databases()),
        is_tenant_admin=admin,
    )


def chat_ctx(
    gw: "Gateway",
    tenant: FakeTenant = ENERGY,
    user: str = "u-analyst",
    message: str = "how many sales rows do we have per month",
    admin: bool = False,
) -> ServerContext:
    """A user's chat turn about the data, opened by the gateway the way the chat entry point opens it (ADR-14)."""
    return gw.open_turn(ctx(tenant, user, admin), message=message)


DIM = 256
_WORD = re.compile(r"[a-z0-9]+")


def _stem(word: str) -> str:
    for suffix in ("ation", "ing", "ies", "es", "s", "ed"):
        if len(word) > len(suffix) + 3 and word.endswith(suffix):
            return word[: -len(suffix)]
    return word


def fake_embed(texts: list[str], kind: str) -> list[list[float]]:
    out = []
    for text in texts:
        vec = [0.0] * DIM
        for word in _WORD.findall((text or "").lower()):
            if len(word) < 3:
                continue
            h = int(hashlib.sha256(_stem(word).encode()).hexdigest(), 16)
            vec[h % DIM] += 1.0
        norm = math.sqrt(sum(v * v for v in vec)) or 1.0
        out.append([v / norm for v in vec])
    return out
