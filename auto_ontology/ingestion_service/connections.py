# SPDX-FileCopyrightText: Copyright (c) 2024-2026, NVIDIA CORPORATION & AFFILIATES.
# All rights reserved.
# SPDX-License-Identifier: Apache-2.0

"""Resolve configured connections for the ingestion-service schedulers.

Connections come from the catalog (Vault-resolved) when it has any, otherwise
from the ``CONNECTION_STRINGS`` env var — the same precedence as
:func:`auto_ontology.connectors.registry.get_connectors`, which the data
scheduler ingests through. The semantic scheduler must see the *same* set: with
the env var winning here, a database added in Settings → Connections was
ingested but never compiled (no terms, no semantic layer).
"""

from __future__ import annotations

import logging
import os

from auto_ontology.connectors.connection_string_factory import build_connection_string
from auto_ontology.connectors.registry import (
    create_connector,
    parse_connection_strings,
)
from auto_ontology.dal.connections import list_connections

logger = logging.getLogger(__name__)


def resolve_connection_strings() -> list[str]:
    """Return the connection strings to process this pass (the catalog, else the env var)."""
    try:
        stored = [build_connection_string(conn) for conn in list_connections()]
    except Exception:
        logger.exception("connections: failed to load from the store")
        stored = []
    if stored:
        return stored
    connections = parse_connection_strings(os.environ.get("CONNECTION_STRINGS", ""))
    if connections:
        logger.info("connections: using CONNECTION_STRINGS env (%d)", len(connections))
    return connections


def resolve_database_names() -> list[str]:
    """Return the distinct database names behind the configured connections.

    The name is read from the connector (``SELECT current_database()`` on
    Postgres, etc.) so it matches exactly what ingestion used as the catalog /
    VDB key — the same value ``run_ingest`` derives. A connection that can't be
    opened is skipped rather than failing the whole pass.
    """
    names: list[str] = []
    for connection_string in resolve_connection_strings():
        try:
            connector = create_connector(connection_string)
        except Exception:
            logger.exception("connections: failed to open connector; skipping")
            continue
        try:
            name = str(connector.database_name or "").strip()
        finally:
            connector.close()
        if name:
            names.append(name)
    # Preserve order, drop duplicates.
    return list(dict.fromkeys(names))
