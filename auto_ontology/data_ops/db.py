"""Connections for Data Operations (the platform's own Postgres; one database per name)."""

from __future__ import annotations

import os
from typing import Any


def connect(db: str, *, read_only: bool = False) -> Any:
    import psycopg  # noqa: PLC0415
    from psycopg.rows import dict_row  # noqa: PLC0415

    opts = "-c statement_timeout=120000" + (
        " -c default_transaction_read_only=on" if read_only else ""
    )
    return psycopg.connect(
        host=os.environ.get("POSTGRES_HOST", "localhost"),
        port=int(os.environ.get("POSTGRES_PORT", "5432")),
        user=os.environ.get("POSTGRES_USER", "postgres"),
        password=os.environ.get("POSTGRES_PASSWORD", ""),
        dbname=db,
        row_factory=dict_row,
        options=opts,
    )
