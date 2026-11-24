"""Data → Data Operations reads the checks as each kind of run recorded them, and calls nothing passed that was not."""

from auto_ontology.server.data_operations import _checks


def test_a_feed_runs_checks_are_read_per_table() -> None:
    checks = {
        "flaring_daily": {
            "sum_co2e_t": {"ok": True, "source": "35.83", "warehouse": "35.83"},
            "no_negative_measures": {"ok": True},
            "source_to_warehouse_count": {"ok": False, "source": 3, "warehouse": 2},
        }
    }
    out = {(c["table"], c["check"]): c for c in _checks(checks)}
    assert out[("flaring_daily", "sum_co2e_t")] == {
        "table": "flaring_daily",
        "check": "sum_co2e_t",
        "ok": True,
        "source": "35.83",
        "warehouse": "35.83",
    }
    assert out[("flaring_daily", "source_to_warehouse_count")]["ok"] is False
    assert out[("flaring_daily", "no_negative_measures")]["source"] is None


def test_an_etl_runs_checks_are_read_for_the_batch() -> None:
    checks = {
        "unmapped_codes": [],
        "unique_source_record_id": True,
        "equivalent_to_warehouse": {
            "ok": True,
            "candidate_hash": "sha256:a",
            "warehouse_hash": "sha256:a",
        },
        "source_to_candidate_amount": {
            "ok": True,
            "candidate": "1.00",
            "batch_source": "1.00",
        },
        "FIN-DQ-03_balanced_documents": {"unbalanced": ["DOC-1"]},
    }
    out = {c["check"]: c for c in _checks(checks)}
    assert (
        out["unmapped_codes"]["ok"] is True
        and out["unique_source_record_id"]["ok"] is True
    )
    assert (
        out["source_to_candidate_amount"]["source"] == "1.00"
        and out["source_to_candidate_amount"]["warehouse"] == "1.00"
    )
    assert out["FIN-DQ-03_balanced_documents"]["ok"] is False
    assert all(c["table"] is None for c in out.values())


def test_a_failed_run_with_only_an_error_has_no_checks() -> None:
    assert _checks({"error": "syntax error"}) == []
    assert _checks(None) == []


def test_only_an_administrator_reads_their_own_organisations_data_operations(
    monkeypatch,
) -> None:  # noqa: ANN001
    import asyncio
    from types import SimpleNamespace

    import pytest
    from fastapi import HTTPException

    from auto_ontology.server import data_operations, tenancy

    own = SimpleNamespace(tenant_id="corvane_energy_group")
    seen: list[str] = []
    monkeypatch.setattr(tenancy, "require", lambda request: own)
    monkeypatch.setattr(
        tenancy,
        "is_org_admin",
        lambda uid, tid: uid == "u-admin" and tid == own.tenant_id,
    )
    monkeypatch.setattr(
        data_operations,
        "view",
        lambda t: seen.append(t.tenant_id) or {"tenant": t.tenant_id, "dagster": {}},
    )
    monkeypatch.setattr(tenancy, "is_platform_admin", lambda uid: False)

    class Req:
        def __init__(self, uid: str) -> None:
            self.headers = {tenancy.USER_HEADER: uid}

    with pytest.raises(HTTPException) as e:
        asyncio.run(data_operations.get_view(Req("u-member")))  # type: ignore[arg-type]
    assert e.value.status_code == 403 and seen == []
    # an organisation's administrator is not a platform administrator: no links into Dagster's own UI
    assert asyncio.run(data_operations.get_view(Req("u-admin"))) == {  # type: ignore[arg-type]
        "tenant": "corvane_energy_group",
        "dagster": {"full_ui": False},
        "full_ui": False,
    }
    assert seen == ["corvane_energy_group"]


def test_a_pipeline_names_only_plain_schemas_and_tables() -> None:
    import pytest

    from auto_ontology.data_ops import copy_pipeline

    assert copy_pipeline._ident("treasury", "x") == "treasury"
    for bad in ("Treasury", "1x", "a-b", 'x"; drop', ""):
        with pytest.raises(ValueError):
            copy_pipeline._ident(bad, "The target schema")


def test_every_step_of_the_flow_refuses_a_member_who_is_not_an_administrator(
    monkeypatch,
) -> None:  # noqa: ANN001
    import asyncio
    from types import SimpleNamespace

    import pytest
    from fastapi import HTTPException

    from auto_ontology.server import data_operations, tenancy

    own = SimpleNamespace(tenant_id="corvane_energy_group")
    monkeypatch.setattr(tenancy, "require", lambda request: own)
    monkeypatch.setattr(tenancy, "is_org_admin", lambda uid, tid: False)

    class Req:
        headers = {tenancy.USER_HEADER: "u-member"}

    calls = [
        data_operations.connect_source(
            data_operations.ConnectBody(database="corvane_treasury"), Req()
        ),
        data_operations.source_tables("corvane_treasury", Req()),
        data_operations.create_pipeline(
            data_operations.PipelineBody(
                name="Treasury",
                source_db="corvane_treasury",
                tables=["treasury.fx_deal"],
                target_schema="treasury",
            ),
            Req(),
        ),
        data_operations.get_pipeline("treasury", Req()),
        data_operations.run_pipeline("treasury", Req()),
        data_operations.dagster_run("abc", Req()),
        data_operations.publish_pipeline("treasury", Req()),
    ]
    for c in calls:
        with pytest.raises(HTTPException) as e:
            asyncio.run(c)  # type: ignore[arg-type]
        assert e.value.status_code == 403


def test_health_combines_the_latest_run_freshness_and_checks() -> None:
    from datetime import datetime, timedelta, timezone

    from auto_ontology.server.data_operations import health

    now = datetime(2026, 11, 20, 12, tzinfo=timezone.utc)
    ok_q = {"passed": 5, "failed": 0, "error": None}

    def run(status: str, hours: float) -> dict:
        return {"status": status, "started_at": now - timedelta(hours=hours)}

    assert (
        health("reconcile.erp", run("SUCCEEDED", 3), ok_q, None, now)["health"]
        == "Healthy"
    )
    late = health("feed.x_trading", run("SUCCEEDED", 27), ok_q, None, now)
    assert late["health"] == "Warning" and late["freshness"] == "late"
    assert (
        health("reconcile.erp", run("BLOCKED", 1), {**ok_q, "failed": 1}, None, now)[
            "health"
        ]
        == "Degraded"
    )
    manual = health(
        "copy.treasury", run("SUCCEEDED", 300), ok_q, {"schedule": "manual"}, now
    )
    assert (
        manual["health"] == "Healthy"
        and manual["freshness"] == "no expectation"
        and manual["due_by"] is None
    )
    nothing = health(
        "copy.x",
        run("NO_CHANGE", 1),
        {"passed": 0, "failed": 0, "error": None},
        {"schedule": "manual"},
        now,
    )
    assert nothing["health"] == "Unknown"


def test_the_month_being_closed_and_a_month_asked_for() -> None:
    from datetime import date

    import pytest
    from fastapi import HTTPException

    from auto_ontology.server.data_operations import _month

    assert _month("2026-10") == date(2026, 10, 1) and _month("2026-10-01") == date(
        2026, 10, 1
    )
    today = date.today()
    prev = _month(None)
    assert prev < date(today.year, today.month, 1) and prev.day == 1
    with pytest.raises(HTTPException):
        _month("October")


def test_a_month_is_certified_only_when_ready_and_with_a_reason(monkeypatch) -> None:  # noqa: ANN001
    from datetime import date

    import pytest

    from auto_ontology.data_ops import close

    state = {"ready": False}
    monkeypatch.setattr(
        close,
        "readiness",
        lambda t, w, p: {
            "entities": [
                {
                    "entity_id": "up",
                    "ready": state["ready"],
                    "fingerprint": "sha256:x",
                    "certification": None,
                }
            ]
        },
    )
    with pytest.raises(ValueError, match="reason"):
        close.record("t", "w", "up", date(2026, 10, 1), "certify", "short", "u")
    with pytest.raises(ValueError, match="loaded and reconciled"):
        close.record(
            "t",
            "w",
            "up",
            date(2026, 10, 1),
            "certify",
            "Reviewed the October close",
            "u",
        )
    with pytest.raises(ValueError, match="not certified"):
        close.record(
            "t", "w", "up", date(2026, 10, 1), "revoke", "Wrong figures in GL", "u"
        )
    with pytest.raises(LookupError):
        close.record(
            "t",
            "w",
            "dn",
            date(2026, 10, 1),
            "certify",
            "Reviewed the October close",
            "u",
        )


def test_finance_checks_find_exceptions_beyond_the_tolerance(monkeypatch) -> None:  # noqa: ANN001
    from datetime import date

    from auto_ontology.data_ops import close

    class Conn:
        def __init__(self, db: str) -> None:
            self.db = db

        def __enter__(self):  # noqa: ANN204
            return self

        def __exit__(self, *a) -> None:  # noqa: ANN002
            return None

        def execute(self, sql: str, args: dict):  # noqa: ANN201
            rows: list[dict] = []
            if (
                "GROUP BY 1" in sql and "account_id AS account" in sql
            ):  # account totals: one differs by 0.01
                rows = [
                    {"account": "400100", "total": 10.0},
                    {"account": "610100", "total": -4.0},
                ]
                if self.db == "wh":
                    rows = [
                        {"account": "400100", "total": 10.0},
                        {"account": "610100", "total": -4.01},
                    ]
            elif (
                "pl_sign" in sql and "abs(g.pl_amount_usd_m" in sql
            ):  # sign: one line wrong
                rows = [
                    {
                        "record": "DOC-1",
                        "account": "610100",
                        "expected": "-1.0",
                        "found": "1.0",
                    }
                ]
            if (
                "to_regclass" in sql
            ):  # the EBITDA series: up's exists, no other entity's
                rows = [{"r": "x" if args[0].endswith("_up_monthly") else None}]
            return type(
                "R",
                (),
                {"fetchall": lambda _self: rows, "fetchone": lambda _self: rows[0]},
            )()

    monkeypatch.setattr(close, "connect", lambda db, read_only=False: Conn(db))
    monkeypatch.setitem(
        close.CHECKS["corvane_energy_group"][2]["per_account"], "db", "src"
    )
    out = {
        c["id"]: c
        for c in close.finance_checks(
            "corvane_energy_group", "wh", "up", date(2026, 10, 1)
        )
    }
    assert (
        out["sign"]["status"] == "failed"
        and out["sign"]["exceptions"][0]["record"] == "DOC-1"
    )
    assert out["accounts"]["status"] == "failed" and out["accounts"]["compared"] == 2
    assert [x["account"] for x in out["accounts"]["exceptions"]] == ["610100"]
    assert out["mapping"]["status"] == "passed" and out["capex"]["status"] == "passed"
    assert out["ebitda"]["status"] == "passed"
    # an entity without an EBITDA series in the warehouse: said, not an error
    other = {
        c["id"]: c
        for c in close.finance_checks(
            "corvane_energy_group", "wh", "dn", date(2026, 10, 1)
        )
    }
    assert other["ebitda"]["status"] == "not applicable"
    assert "ebitda_dn_monthly" in other["ebitda"]["why"]
    assert (
        out["balanced"]["status"] == "not applicable"
        and "P&L lines only" in out["balanced"]["why"]
    )


def test_signals_open_one_incident_per_occurrence_with_its_severity(
    monkeypatch,
) -> None:  # noqa: ANN001
    from types import SimpleNamespace

    from auto_ontology.data_ops import close, copy_pipeline
    from auto_ontology.server import data_operations as dops

    t = SimpleNamespace(tenant_id="corvane_energy_group", catalog_database="w")
    monkeypatch.setattr(
        dops,
        "view",
        lambda _t: {
            "pipelines": [
                {
                    "pipeline": "copy.treasury",
                    "latest": {"status": "BLOCKED", "run_id": "run-1"},
                    "freshness": "on time",
                },
                {
                    "pipeline": "feed.x",
                    "latest": {"status": "SUCCEEDED", "run_id": "run-2"},
                    "freshness": "late",
                    "expected_every_hours": 24,
                    "age_hours": 30.0,
                    "due_by": "2026-11-20T08:00:00+00:00",
                },
                {
                    "pipeline": "reconcile.erp",
                    "latest": {"status": "SUCCEEDED", "run_id": "run-3"},
                    "freshness": "on time",
                },
            ],
            "quality": [{"pipeline": "copy.treasury", "failed": 2, "error": None}],
        },
    )
    monkeypatch.setattr(
        copy_pipeline,
        "list_pipelines",
        lambda _t: [{"pipeline_id": "treasury", "created_by": "u-7"}],
    )
    monkeypatch.setattr(
        close,
        "readiness",
        lambda *_a: {
            "entities": [
                {
                    "entity_id": "up",
                    "entity_name": "Corvane Upstream",
                    "fingerprint": "sha256:b",
                    "state": "changed since certified",
                    "certification": {"by_user": "u-9", "fingerprint": "sha256:a"},
                    "checks": [
                        {
                            "id": "accounts",
                            "label": "Account totals: ERP = warehouse",
                            "status": "failed",
                            "exception_count": 1,
                        }
                    ],
                },
                {
                    "entity_id": "dn",
                    "entity_name": "Corvane R&M",
                    "fingerprint": "sha256:c",
                    "state": "ready to certify",
                    "certification": None,
                    "checks": [{"label": "P&L sign convention", "status": "passed"}],
                },
            ]
        },
    )
    monkeypatch.setattr(dops, "_streak_start", lambda tid, name: "run-0")
    monkeypatch.setattr(close, "certified_months", lambda tid, since: [])
    out = {s["kind"]: s for s in dops._pipeline_signals(t) + dops._close_signals(t)}
    assert (
        out["pipeline failed"]["severity"] == "High"
        and out["pipeline failed"]["owner"] == "u-7"
    )
    assert (
        # one incident for the whole failure streak, keyed by its first run
        out["pipeline failed"]["signal_key"] == "failing:copy.treasury:run-0"
        and "2 checks failed" in out["pipeline failed"]["detail"]
    )
    assert out["pipeline late"]["severity"] == "Medium" and out["pipeline late"][
        "signal_key"
    ].startswith("late:feed.x:")
    assert (
        out["finance check failed"]["severity"] == "High"
        and "1 exceptions" in out["finance check failed"]["detail"]
    )
    assert out["finance check failed"]["signal_key"].endswith(":accounts")
    assert out["changed after certification"]["owner"] == "u-9"
    assert out["changed after certification"]["signal_key"].endswith(":sha256:a")
    assert len(out) == 4  # nothing for the healthy reconciliation or the ready entity


def test_a_signal_family_that_fails_does_not_stop_the_sweep_or_clear_its_incidents(
    monkeypatch,
) -> None:  # noqa: ANN001
    from types import SimpleNamespace

    from auto_ontology.data_ops import incidents
    from auto_ontology.server import data_operations as dops

    def broken(_t):  # noqa: ANN001, ANN202
        raise RuntimeError("the ERP is down")

    ok = {"kind": "pipeline late", "signal_key": "late:x"}
    monkeypatch.setattr(
        dops,
        "SIGNALS",
        (
            (lambda _t: [ok], ("pipeline failed", "pipeline late")),
            (broken, ("finance check failed",)),
        ),
    )
    seen = {}
    monkeypatch.setattr(
        incidents,
        "sync",
        lambda tid, sig, checked: (
            seen.update(sig=sig, checked=checked) or {"opened": 1, "cleared": 0}
        ),
    )
    out = dops.sweep_incidents(SimpleNamespace(tenant_id="t"))
    assert seen == {"sig": [ok], "checked": ["pipeline failed", "pipeline late"]}
    assert out["opened"] == 1 and "the ERP is down" in out["errors"][0]


def test_an_open_month_is_not_certified(monkeypatch) -> None:  # noqa: ANN001
    from datetime import date

    import pytest

    from auto_ontology.data_ops import close

    monkeypatch.setattr(
        close,
        "readiness",
        lambda t, w, p: {
            "entities": [
                {
                    "entity_id": "up",
                    "ready": True,
                    "fingerprint": "f",
                    "certification": None,
                }
            ]
        },
    )
    with pytest.raises(ValueError, match="ended"):
        close.record(
            "t",
            "w",
            "up",
            date.today().replace(day=1),
            "certify",
            "Reviewed it all",
            "u",
        )


def _cols(*spec: tuple) -> list[dict]:
    return [
        {"name": n, "type": t, "numeric": False, "pk": pk, "cursor": cur}
        for n, t, pk, cur in spec
    ]


def test_schema_changes_are_found_and_only_added_columns_may_pass() -> None:
    from auto_ontology.data_ops.copy_pipeline import breaking, schema_diff

    snap = {
        "s.t": _cols(
            ("id", "text", True, None),
            ("d", "date", False, "date"),
            ("v", "numeric(12,2)", False, None),
        )
    }
    p = {"tables": ["s.t"], "schema_snapshot": snap}
    same = schema_diff(p, {"s.t": snap["s.t"]})
    assert same == {}
    added = schema_diff(
        p, {"s.t": [*snap["s.t"], *_cols(("note", "text", False, None))]}
    )
    assert added["s.t"]["added"] == ["note"] and breaking(added, "add_columns") == []
    assert breaking(added, "block") == ["s.t: new columns waiting for approval (note)"]
    retyped = schema_diff(
        p,
        {
            "s.t": _cols(
                ("id", "text", True, None),
                ("d", "date", False, "date"),
                ("v", "numeric(14,2)", False, None),
            )
        },
    )
    assert breaking(retyped, "add_columns") == [
        "s.t: types changed (v: numeric(12,2) → numeric(14,2))"
    ]
    removed = schema_diff(
        p, {"s.t": _cols(("id", "text", True, None), ("d", "date", False, "date"))}
    )
    assert "columns removed (v)" in breaking(removed, "add_columns")[0]
    rekeyed = schema_diff(
        p,
        {
            "s.t": _cols(
                ("id", "text", False, None),
                ("d", "date", True, "date"),
                ("v", "numeric(12,2)", False, None),
            )
        },
    )
    assert breaking(rekeyed, "add_columns") == ["s.t: the primary key changed"]
    assert breaking(schema_diff(p, {}), "add_columns") == ["s.t: the table is gone"]


def test_an_incremental_load_needs_a_key_and_a_date_timestamp_or_integer_cursor() -> (
    None
):
    import pytest

    from auto_ontology.data_ops.copy_pipeline import _check_modes

    have = {
        "s.t": _cols(
            ("id", "text", True, None),
            ("d", "date", False, "date"),
            ("n", "text", False, None),
        ),
        "s.nokey": _cols(("d", "date", False, "date")),
    }
    ok = _check_modes(
        ["s.t"], have, {"s.t": {"mode": "incremental", "cursor": "d", "lookback": 5}}
    )
    assert ok["s.t"] == {
        "mode": "incremental",
        "cursor": "d",
        "cursor_kind": "date",
        "lookback": 5,
    }
    assert _check_modes(["s.t"], have, {})["s.t"] == {"mode": "full"}
    with pytest.raises(ValueError, match="no primary key"):
        _check_modes(
            ["s.nokey"], have, {"s.nokey": {"mode": "incremental", "cursor": "d"}}
        )
    with pytest.raises(ValueError, match="date, timestamp or integer"):
        _check_modes(["s.t"], have, {"s.t": {"mode": "incremental", "cursor": "n"}})
    with pytest.raises(ValueError, match="look-back"):
        _check_modes(
            ["s.t"],
            have,
            {"s.t": {"mode": "incremental", "cursor": "d", "lookback": 400}},
        )


def test_dagster_jobs_and_links_stay_within_the_organisation(monkeypatch) -> None:  # noqa: ANN001
    from auto_ontology.server import data_operations, tenancy

    monkeypatch.setattr(
        data_operations.copy_pipeline,
        "list_pipelines",
        lambda tid: [{"pipeline_id": "treasury"}] if tid == "acme" else [],
    )
    acme = type("T", (), {"tenant_id": "acme"})()
    # exact names: another organisation whose id starts the same never matches
    assert data_operations.jobs_of(acme) == {"reconcile__acme", "copy__acme__treasury"}
    assert "copy__acme_x__treasury" not in data_operations.jobs_of(acme)
    url = data_operations.dagster_client.PUBLIC_URL
    monkeypatch.setattr(tenancy, "is_platform_admin", lambda uid: uid == "root")
    out = {
        "url": f"{url}/runs/1",
        "runs": [{"dagster_url": f"{url}/runs/2", "x": "keep"}],
        "dagster": {},
    }
    assert data_operations._strip(dict(out), "someone") == {
        "url": "",
        "runs": [{"dagster_url": "", "x": "keep"}],
        "dagster": {"full_ui": False},
        "full_ui": False,
    }
    assert data_operations._strip(dict(out), "root")["url"] == f"{url}/runs/1"


def test_only_provisioned_databases_can_be_connected(monkeypatch) -> None:  # noqa: ANN001
    from contextlib import contextmanager

    from auto_ontology.data_ops import db
    from auto_ontology.server import data_operations, tenancy

    def T(tid: str, dbs: list[str]):  # noqa: ANN202, N802
        return type("T", (), {"tenant_id": tid, "databases": lambda self: dbs})()

    acme, other = T("acme", ["acme_wh"]), T("other", ["acme_crm"])
    monkeypatch.setattr(tenancy, "all_tenants", lambda: [acme, other])

    class C:
        def execute(self, sql, args):  # noqa: ANN001, ANN201
            names = args[0]
            return type(
                "R", (), {"fetchall": lambda self: [{"datname": n} for n in names]}
            )()

    @contextmanager
    def fake(*a, **k):  # noqa: ANN002, ANN003, ANN202
        yield C()

    monkeypatch.setattr(db, "connect", fake)
    # nothing provisioned: nothing offered, whatever the server holds under the organisation's name
    monkeypatch.setattr(tenancy, "offered_sources", lambda tid: [])
    assert data_operations.addable(acme) == []
    # provisioned: offered, except what it reads already and what another organisation reads
    monkeypatch.setattr(
        tenancy, "offered_sources", lambda tid: ["acme_treasury", "acme_wh", "acme_crm"]
    )
    assert data_operations.addable(acme) == ["acme_treasury"]
