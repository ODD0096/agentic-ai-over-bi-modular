"""The organisation's documents in the catalog (owner, 19 Nov 2026: "put the PDFs in an unstructured repository, link
them to the ontology and show them in the catalog").

A document lives in the platform's document store (``harness_rag``: a source per repository, a document per file). It is
linked to the ontology through the rows read from it: a data-contract entity with a ``document_id`` column cites the
documents its rows came from, so each such document belongs to that entity's Term (e.g. a peer's interim statement to
"Peer Financial Statement Line", the analyst benchmark report to "Industry Benchmark"). Nothing is linked by hand and
nothing is guessed: a document no row cites has no Term.
"""

from __future__ import annotations

import re
from pathlib import Path
from typing import Any

import yaml

MODULES = Path(__file__).resolve().parents[3] / "modules"


def _cited_tables(tenant_id: str) -> list[tuple[str, str, str]]:
    """(term, schema, table) for every contract entity with a document_id column, as this organisation binds it."""
    out = []
    for binding in MODULES.glob(f"*/data/bindings/{tenant_id}.yaml"):
        # a module's contract may come in parts (contract.yaml, contract.cockpit.yaml …): every part's entities count
        contract: dict = {"entities": {}}
        for part in sorted(binding.parents[1].glob("contract*.yaml")):
            contract["entities"].update((yaml.safe_load(part.read_text()) or {}).get("entities") or {})
        sql = (yaml.safe_load(binding.read_text()) or {}).get("with") or ""
        tables = {m.group(1): (m.group(3), m.group(4))
                  for m in re.finditer(r"(\w+) AS NOT MATERIALIZED \((.*?)FROM\s+(\w+)\.(\w+)\)", sql, re.S)}
        for name, entity in (contract.get("entities") or {}).items():
            if "document_id" in (entity.get("columns") or {}) and name in tables:
                out.append((entity.get("term") or name, *tables[name]))
    return out


def document_terms(tenant_id: str, database: str) -> dict[str, list[str]]:
    """document_id -> the Terms whose rows cite it."""
    from auto_ontology.server.packs import tenantdb  # noqa: PLC0415

    links: dict[str, list[str]] = {}
    for term, schema, table in _cited_tables(tenant_id):
        try:
            rows = tenantdb.query(database, f'SELECT DISTINCT document_id FROM "{schema}"."{table}"')
        except Exception:  # noqa: BLE001 — a table not loaded yet links nothing
            continue
        for r in rows:
            if r.get("document_id"):
                links.setdefault(str(r["document_id"]), []).append(term)
    return links


def list_documents(tenant_id: str, database: str) -> dict[str, Any]:
    """The organisation's repositories with their documents, each with its status and its Terms."""
    from psycopg.rows import dict_row  # noqa: PLC0415

    from auto_ontology.harness.rag import store  # noqa: PLC0415

    s = store.schema_name()
    try:
        with store.connect() as conn, conn.cursor(row_factory=dict_row) as cur:
            sources = cur.execute(
                f"SELECT source_id, name, owner, connector, synthetic FROM {s}.source WHERE tenant_id = %s ORDER BY name",
                (tenant_id,),
            ).fetchall()
            docs = cur.execute(
                f"SELECT source_id, document_id, title, filename, status, status_reason, effective_date, chunk_count "
                f"FROM {s}.document WHERE tenant_id = %s ORDER BY source_id, effective_date DESC NULLS LAST, title",
                (tenant_id,),
            ).fetchall()
    except Exception:  # noqa: BLE001 — no document store yet: no documents
        return {"sources": []}
    terms = document_terms(tenant_id, database)
    by_source: dict[str, list[dict[str, Any]]] = {}
    for d in docs:
        d["effective_date"] = d["effective_date"].isoformat() if d["effective_date"] else None
        d["terms"] = sorted(set(terms.get(d["document_id"], [])))
        by_source.setdefault(d["source_id"], []).append(d)
    return {"sources": [{**src, "documents": by_source.get(src["source_id"], [])} for src in sources]}
