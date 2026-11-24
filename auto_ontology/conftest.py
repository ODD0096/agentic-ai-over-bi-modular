"""Suite-wide test settings.

The schema allow-list (S-4) reads a warehouse's catalogued schemas from the catalog database. Most tests run SQL
against fake or throw-away databases that have no catalog, so the suite switches the check off by default; the
tests of the allow-list itself (``harness/tests/test_schema_allowlist.py``) switch it back on.
"""

from __future__ import annotations

import pytest


@pytest.fixture(autouse=True)
def _schema_allowlist_off_unless_tested(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("AO_SQL_SCHEMA_ALLOWLIST", "0")
