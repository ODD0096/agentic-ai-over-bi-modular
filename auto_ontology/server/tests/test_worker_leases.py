"""Background workers under several replicas and restarts at any time (a throwaway database per test).

Covers: the AI refresh lease (a crash mid-run is reclaimed and the organisation refreshed again; two claims cannot
both win; a failing stamp part keeps its last value), a poison forecast explanation ending failed after MAX_ATTEMPTS
with a backoff, a designed deck past its deadline unblocking the queue, an idempotent deck re-post after a crash,
per-organisation fairness in the deck queue, a failed weekly report retried and visible, the automation scheduler's
one-transaction queueing and unique version numbers, and workers that do not start at import.
"""

from __future__ import annotations

import asyncio
import json
import os
import subprocess
import sys
import threading
import time
import uuid
from datetime import datetime, timedelta, timezone
from types import SimpleNamespace
from typing import Any

import pytest

psycopg = pytest.importorskip("psycopg")
from psycopg.rows import dict_row  # noqa: E402

from auto_ontology.server import advisory_locks, tenancy  # noqa: E402


def _admin_dsn() -> str:
    return tenancy._dsn("postgres")  # noqa: SLF001


@pytest.fixture
def db(monkeypatch: pytest.MonkeyPatch) -> str:
    """A throwaway database standing in for platform_store and ecl_narrator; dropped afterwards."""
    if not os.environ.get("POSTGRES_USER") and not os.environ.get("PLATFORM_STORE_URL"):
        pytest.skip("POSTGRES_* not set")
    name = f"leasetest_{uuid.uuid4().hex[:12]}"
    try:
        with psycopg.connect(_admin_dsn(), autocommit=True, connect_timeout=5) as admin:
            admin.execute(f'CREATE DATABASE "{name}"')
    except Exception as exc:  # noqa: BLE001
        pytest.skip(f"Postgres unreachable: {exc}")
    dsn = _admin_dsn().rsplit("/", 1)[0] + "/" + name
    real = tenancy._dsn  # noqa: SLF001
    monkeypatch.setattr(tenancy, "_dsn", lambda d: dsn if d == tenancy.DB else real(d))
    monkeypatch.setattr(tenancy, "ensure", lambda: None)
    yield dsn
    with psycopg.connect(_admin_dsn(), autocommit=True) as admin:
        admin.execute(f'DROP DATABASE IF EXISTS "{name}" WITH (FORCE)')


def _q(dsn: str, sql: str, args: Any = (), one: bool = False) -> Any:
    with psycopg.connect(dsn, autocommit=True, row_factory=dict_row) as c:
        cur = c.execute(sql, args)
        if cur.description is None:
            return None
        return cur.fetchone() if one else cur.fetchall()


TENANT = SimpleNamespace(tenant_id="t1", dashboard_kind="pack", display_name="Org One", catalog_database="cat1", synthetic=False)


# ----------------------------------------------------------------------------------------------- registry


def test_every_worker_has_its_own_lock_key():
    keys = advisory_locks.ALL
    assert len(set(keys.values())) == len(keys)
    from auto_ontology.server.packs import designed, refresh, reports
    from auto_ontology.server.predict import explain

    assert len({refresh.LOCK_KEY, designed.LOCK_KEY, reports.LOCK_KEY, explain.LOCK_KEY}) == 4


def test_workers_do_not_start_at_import():
    """Importing the modules (OpenAPI generation, tests, the CLI) starts no thread; only the lifespan does."""
    code = ("import threading\n"
            "import auto_ontology.server.ecl_dashboard.automation, auto_ontology.server.ecl_dashboard.agent_tasks\n"
            "import auto_ontology.server.packs.refresh, auto_ontology.server.packs.designed, auto_ontology.server.packs.reports\n"
            "import auto_ontology.server.predict.explain\n"
            "print(sorted(t.name for t in threading.enumerate()))\n")
    env = {k: v for k, v in os.environ.items() if k not in ("ECL_AUTOMATION_SCHEDULER", "ECL_AGENT_TASKS_WORKER")}
    out = subprocess.run([sys.executable, "-c", code], capture_output=True, text=True, env=env, timeout=240)
    assert out.returncode == 0, out.stderr[-2000:]
    names = out.stdout.strip().splitlines()[-1]
    for worker in ("automation-scheduler", "ecl-agent-tasks", "ai-refresh", "designed-decks", "pack-reports", "forecast-explanations"):
        assert worker not in names


# ----------------------------------------------------------------------------------------------- AI refresh


@pytest.fixture
def refresh(db: str, monkeypatch: pytest.MonkeyPatch):
    from auto_ontology.server.packs import refresh as R

    monkeypatch.setattr(R, "_ready", False)
    R._ensure()
    return R


def test_a_live_lease_blocks_a_second_claim_and_a_lapsed_one_is_free(refresh, db):
    first = refresh.claim("t1")
    assert first and refresh.claim("t1") is None  # another replica, or an administrator's "run now"
    _q(db, "UPDATE ai_refresh_state SET lease_until = now() - interval '1 second' WHERE tenant_id='t1'")
    second = refresh.claim("t1")
    assert second and second != first


def test_a_crash_mid_run_is_reclaimed_and_the_organisation_refreshed_again(refresh, db, monkeypatch):
    # a run of a process that died: its lease lapsed, its run row is still 'running', the old stamp is kept
    _q(db, """INSERT INTO ai_refresh_state (tenant_id, data_stamp, running, lease_owner, lease_until, running_since)
              VALUES ('t1', 'old-stamp', true, 'other-host:1:dead', now() - interval '1 minute', now() - interval '20 minutes')""")
    _q(db, "INSERT INTO ai_refresh_run (tenant_id, trigger, status, lease_owner) VALUES ('t1', 'data changed', 'running', 'other-host:1:dead')")
    assert refresh.reclaim() == 1
    st = _q(db, "SELECT * FROM ai_refresh_state WHERE tenant_id='t1'", one=True)
    assert st["lease_owner"] is None and not st["running"] and st["data_stamp"] == "old-stamp"
    assert _q(db, "SELECT status FROM ai_refresh_run", one=True)["status"] == "interrupted"

    # the next check sees new data and starts a run that holds the lease (regenerate itself is stubbed here)
    monkeypatch.setattr(refresh, "stamp_parts", lambda tenant, previous=None: ("new-stamp", "2026-11-01", {"asof": "2026-11-01"}, []))
    started: list[str] = []
    done = threading.Event()

    def fake_regenerate(tenant, trigger, requested_by=None, token=None):
        started.append(token)
        done.set()

    monkeypatch.setattr(refresh, "regenerate", fake_regenerate)
    assert refresh.check(TENANT) is True
    assert done.wait(5) and started[0]
    assert _q(db, "SELECT lease_owner FROM ai_refresh_state WHERE tenant_id='t1'", one=True)["lease_owner"] == started[0]
    assert refresh.check(TENANT) is False  # held: no second run


def test_at_boot_this_hosts_earlier_process_is_freed_at_once(refresh, db):
    _q(db, """INSERT INTO ai_refresh_state (tenant_id, running, lease_owner, lease_until)
              VALUES ('t1', true, %s, now() + interval '5 minutes')""", (f"{refresh.HOST}:1:previousboot",))
    _q(db, "INSERT INTO ai_refresh_run (tenant_id, trigger, status, lease_owner) VALUES ('t1', 'x', 'running', %s)",
       (f"{refresh.HOST}:1:previousboot",))
    assert refresh.reclaim() == 0  # an ordinary pass waits for the lease to lapse
    assert refresh.reclaim(at_boot=True) == 1
    assert refresh.claim("t1")


def _stub_regenerate_steps(monkeypatch, refresh, fail_cards: bool = False):
    from auto_ontology.server.packs import home, library

    monkeypatch.setattr(library, "tool_setting", lambda tenant_id, tool: {"enabled": False})
    monkeypatch.setattr(home, "cards", lambda t: (_ for _ in ()).throw(RuntimeError("cards down")) if fail_cards else [1, 2])
    monkeypatch.setattr(home, "suggest", lambda t, h, n: {"questions": ["q"]})
    monkeypatch.setattr(refresh, "stamp_parts", lambda tenant, previous=None: ("s2", "2026-11-01", {"asof": "2026-11-01"}, []))


def test_regenerate_gives_the_lease_back_and_moves_the_stamp(refresh, db, monkeypatch):
    _stub_regenerate_steps(monkeypatch, refresh, fail_cards=True)
    out = refresh.regenerate(TENANT, "test")
    assert out["status"] == "done with errors"
    st = _q(db, "SELECT * FROM ai_refresh_state WHERE tenant_id='t1'", one=True)
    assert st["lease_owner"] is None and not st["running"] and st["data_stamp"] == "s2" and st["stamp_parts"] == {"asof": "2026-11-01"}
    assert _q(db, "SELECT status FROM ai_refresh_run", one=True)["status"] == "done with errors"
    assert refresh.regenerate(TENANT, "again")["status"] == "done with errors"  # nothing left blocked


def test_a_part_that_cannot_be_read_keeps_its_last_value(monkeypatch):
    from auto_ontology.server.packs import library, refresh, tenantdb
    from auto_ontology.server.packs import dashboards as D

    pack = {"dashboards": [{"id": "d", "tiles": [{"id": "k", "type": "kpis", "sql": "SELECT 1"}]}]}
    monkeypatch.setattr(D, "pack_for", lambda t: pack)
    monkeypatch.setattr(D, "default_period", lambda p: "quarter")
    monkeypatch.setattr(D, "tile_values", lambda *a: {"asof": "2026-10-31"})
    monkeypatch.setattr(D, "render", lambda sql, v: sql)
    monkeypatch.setattr(tenantdb, "catalog_version", lambda db: "v1")
    monkeypatch.setattr(library, "stamp", lambda t, tool: "abc")
    monkeypatch.setattr(library, "_conn", lambda: (_ for _ in ()).throw(RuntimeError("library down")))
    rows = [{"value": 12}]
    monkeypatch.setattr(tenantdb, "query", lambda db, sql: rows)
    h1, _, parts, failed = refresh.stamp_parts(TENANT, {"prompts": "p:1"})
    assert failed == ["prompts"]

    def broken(db, sql):
        raise TimeoutError("warehouse busy")

    monkeypatch.setattr(tenantdb, "query", broken)
    h2, _, _, failed2 = refresh.stamp_parts(TENANT, parts)
    assert failed2 == ["tile:d/k", "prompts"] and h2 == h1  # a passing error is not a change of data
    monkeypatch.setattr(tenantdb, "query", lambda db, sql: [{"value": 13}])
    assert refresh.stamp_parts(TENANT, parts)[0] != h1  # a real change still is


# ----------------------------------------------------------------------------------------------- explanations

EXPLAIN_DDL = """
CREATE TABLE pi_explanation_run (
    id bigserial PRIMARY KEY, tenant_id text NOT NULL, forecast_run_id bigint NOT NULL, version int NOT NULL DEFAULT 1,
    status text NOT NULL DEFAULT 'queued', attempts int NOT NULL DEFAULT 0, error text,
    created_at timestamptz NOT NULL DEFAULT now(), started_at timestamptz, finished_at timestamptz,
    next_attempt_at timestamptz);
"""


@pytest.fixture
def explain(db: str, monkeypatch: pytest.MonkeyPatch):
    from auto_ontology.server.predict import explain as E
    from auto_ontology.server.predict import store

    _q(db, EXPLAIN_DDL)
    monkeypatch.setattr(store, "ensure", lambda: None)
    monkeypatch.setattr(E, "_ready", True)
    return E


def test_a_poison_explanation_ends_failed_after_max_attempts(explain, db, monkeypatch):
    """The process dies on this job every time (the row stays 'running'): retried with a backoff, then failed."""
    _q(db, "INSERT INTO pi_explanation_run (tenant_id, forecast_run_id) VALUES ('t1', 1)")
    taken: list[int] = []
    monkeypatch.setattr(explain, "process", lambda eid: taken.append(eid))  # never finishes: as if the process died
    for n in range(1, explain.MAX_ATTEMPTS + 1):
        assert explain.tick() == 1
        row = _q(db, "SELECT * FROM pi_explanation_run", one=True)
        assert row["status"] == "running" and row["attempts"] == n
        explain.reap()  # the next lock holder finds it running
        row = _q(db, "SELECT * FROM pi_explanation_run", one=True)
        if n < explain.MAX_ATTEMPTS:
            assert row["status"] == "queued" and row["next_attempt_at"] > datetime.now(timezone.utc)
            assert explain.tick() == 0  # waits for its backoff
            _q(db, "UPDATE pi_explanation_run SET next_attempt_at = now() - interval '1 second'")
    assert row["status"] == "failed" and "3 times" in row["error"]
    assert explain.tick() == 0 and len(taken) == explain.MAX_ATTEMPTS


def test_a_failing_explanation_backs_off_exponentially_then_fails(explain, db, monkeypatch):
    _q(db, "INSERT INTO pi_explanation_run (tenant_id, forecast_run_id) VALUES ('t1', 1)")
    monkeypatch.setattr(tenancy, "all_tenants", lambda: [TENANT])
    monkeypatch.setattr(explain, "calculate", lambda t, rid: (_ for _ in ()).throw(RuntimeError("model store away")))
    waits = []
    for _ in range(explain.MAX_ATTEMPTS):
        assert explain.tick() == 1
        row = _q(db, "SELECT *, extract(epoch FROM next_attempt_at - now()) AS wait FROM pi_explanation_run", one=True)
        if row["status"] == "queued":
            waits.append(float(row["wait"]))
            _q(db, "UPDATE pi_explanation_run SET next_attempt_at = now() - interval '1 second'")
    assert row["status"] == "failed" and "model store away" in row["error"]
    assert len(waits) == explain.MAX_ATTEMPTS - 1 and waits[1] > waits[0] * 1.5
    assert explain.backoff_seconds(1) == explain.RETRY_BASE_S and explain.backoff_seconds(2) == 2 * explain.RETRY_BASE_S


# ----------------------------------------------------------------------------------------------- designed decks


class Runner:
    """The deck runner's HTTP API (claude-cli-proxy/deck_runner.py), in memory."""

    def __init__(self) -> None:
        self.posts: list[dict[str, Any]] = []
        self.busy: dict[str, Any] | None = None
        self.echo = False
        self.states: dict[str, dict[str, Any]] = {}

    def handler(self, request):
        import httpx

        path = request.url.path
        if request.method == "POST" and path == "/slidepoise/runs":
            body = json.loads(request.content)
            self.posts.append(body)
            if self.echo and self.busy and self.busy.get("client_run_id") == body.get("client_run_id"):
                return httpx.Response(200, json={**self.busy, "existing": True})
            if self.busy:
                return httpx.Response(409, json={"detail": f"A deck is being made already ({self.busy['id']})"})
            rid = uuid.uuid4().hex[:12]
            self.busy = {"id": rid, "title": body["title"], "status": "running", "started_at": time.time(),
                         **({"client_run_id": body.get("client_run_id")} if self.echo else {})}
            self.states[rid] = self.busy
            return httpx.Response(200, json=self.busy)
        if request.method == "GET" and path.startswith("/slidepoise/runs/"):
            rid = path.rsplit("/", 1)[-1]
            if rid in self.states:
                return httpx.Response(200, json=self.states[rid])
            return httpx.Response(404, json={"detail": "No such run"})
        return httpx.Response(404, json={"detail": "Not Found"})


@pytest.fixture
def designed(db: str, monkeypatch: pytest.MonkeyPatch):
    import httpx

    from auto_ontology.server.packs import designed as G
    from auto_ontology.server.packs import reports

    runner = Runner()
    real = httpx.Client
    monkeypatch.setattr(G.httpx, "Client", lambda **kw: real(**{**kw, "transport": httpx.MockTransport(runner.handler)}))
    monkeypatch.setattr(G, "_ready", False)
    monkeypatch.setattr(reports, "_ready", False)
    monkeypatch.setattr(tenancy, "all_tenants", lambda: [])
    G._ensure()
    G.runner = runner
    return G


def _deck(db: str, tenant: str = "t1", status: str = "queued", started: str | None = None, run_id: str | None = None,
          client_run_id: str | None = None, title: str = "Overview") -> int:
    data = {"organisation": tenant, "slides": []}
    return _q(db, f"""INSERT INTO pack_designed_deck (tenant_id, owner_id, title, dashboards, period, source, source_slides, data,
                                                     status, run_id, client_run_id, started_at)
                      VALUES (%s, 'u', %s, '["d"]', 'quarter', '\\x00', 5, %s, %s, %s, %s, {started or 'NULL'}) RETURNING id""",
              (tenant, title, json.dumps(data), status, run_id, client_run_id), one=True)["id"]


def test_a_deck_past_its_deadline_unblocks_the_queue(designed, db):
    stuck = _deck(db, status="running", started="now() - interval '3 hours'", run_id="gone1")
    waiting = _deck(db, tenant="t2")
    designed.tick()
    a = _q(db, "SELECT * FROM pack_designed_deck WHERE id=%s", (stuck,), one=True)
    b = _q(db, "SELECT * FROM pack_designed_deck WHERE id=%s", (waiting,), one=True)
    assert a["status"] == "failed" and "within" in a["error"]
    assert b["status"] == "running" and b["run_id"] and b["client_run_id"]
    assert designed.runner.posts[0]["client_run_id"] == b["client_run_id"]


def test_a_deck_left_starting_by_a_crash_reattaches_instead_of_posting_twice(designed, db):
    # the process posted (the runner is making the deck) and stopped before recording the runner's id
    job = _deck(db, status="queued")
    designed.tick()
    first = _q(db, "SELECT * FROM pack_designed_deck WHERE id=%s", (job,), one=True)
    run_id = first["run_id"]
    _q(db, "UPDATE pack_designed_deck SET status='starting', run_id=NULL WHERE id=%s", (job,))
    designed.tick()
    again = _q(db, "SELECT * FROM pack_designed_deck WHERE id=%s", (job,), one=True)
    assert again["status"] == "running" and again["run_id"] == run_id
    assert len(designed.runner.states) == 1  # one deck made, not two


def test_a_runner_that_knows_our_run_id_answers_the_repeat_with_the_same_run(designed, db):
    designed.runner.echo = True
    job = _deck(db)
    designed.tick()
    run_id = _q(db, "SELECT run_id FROM pack_designed_deck WHERE id=%s", (job,), one=True)["run_id"]
    _q(db, "UPDATE pack_designed_deck SET status='starting', run_id=NULL WHERE id=%s", (job,))
    designed.tick()
    row = _q(db, "SELECT * FROM pack_designed_deck WHERE id=%s", (job,), one=True)
    assert row["run_id"] == run_id and len(designed.runner.states) == 1
    assert designed.runner.posts[-1]["client_run_id"] == row["client_run_id"]


def test_a_starting_deck_does_not_take_another_organisations_run(designed, db):
    designed.runner.busy = {"id": "theirs1", "title": "Someone else · t9", "status": "running", "started_at": time.time()}
    designed.runner.states["theirs1"] = designed.runner.busy
    job = _deck(db, status="starting", started="now()", client_run_id="ours")
    designed.tick()
    row = _q(db, "SELECT * FROM pack_designed_deck WHERE id=%s", (job,), one=True)
    assert row["status"] == "queued" and row["run_id"] is None and row["client_run_id"] == "ours"


def test_the_queue_is_fair_between_organisations(designed, db):
    _deck(db, tenant="busy", status="done", started="now() - interval '5 minutes'")
    _deck(db, tenant="busy")
    _deck(db, tenant="busy")
    quiet = _deck(db, tenant="quiet")
    with psycopg.connect(db, autocommit=True, row_factory=dict_row) as c:
        assert designed.next_queued(c)["id"] == quiet


# ----------------------------------------------------------------------------------------------- weekly reports


@pytest.fixture
def reports(db: str, monkeypatch: pytest.MonkeyPatch):
    from auto_ontology.server.packs import library
    from auto_ontology.server.packs import reports as R

    monkeypatch.setattr(R, "_ready", False)
    monkeypatch.setattr(library, "require_tool", lambda tenant_id, tool: None)
    monkeypatch.setattr(tenancy, "all_tenants", lambda: [TENANT])
    R._ensure()
    return R


def test_a_failed_weekly_report_is_retried_and_visible(reports, db, monkeypatch):
    due = datetime.now(timezone.utc) - timedelta(minutes=1)
    sid = _q(db, """INSERT INTO pack_report_schedule (tenant_id, owner_id, title, dashboards, weekday, hour, next_run_at)
                    VALUES ('t1', 'u', 'Weekly', '["d"]', 0, 8, %s) RETURNING id""", (due,), one=True)["id"]
    calls = {"n": 0}

    def build(*a, **k):
        calls["n"] += 1
        if calls["n"] == 1:
            raise RuntimeError("warehouse unreachable")
        return b"pptx", 3

    monkeypatch.setattr(reports, "build_deck", build)
    assert reports.tick() == 0
    run = _q(db, "SELECT * FROM pack_report_run", one=True)
    sch = _q(db, "SELECT * FROM pack_report_schedule", one=True)
    assert run["status"] == "queued" and run["attempts"] == 1 and "warehouse unreachable" in run["error"]
    assert run["next_attempt_at"] > datetime.now(timezone.utc) and sch["next_run_at"] > datetime.now(timezone.utc)

    # visible under Reports: the schedule's last run, with its state and why
    from auto_ontology.server.packs import dashboards as D

    monkeypatch.setattr(reports, "_who", lambda request: (TENANT, "u"))
    monkeypatch.setattr(D, "pack_for", lambda t: {"dashboards": []})
    view = asyncio.run(reports.reports(None))
    assert view["schedules"][0]["last_status"] == "queued" and "warehouse unreachable" in view["schedules"][0]["last_error"]
    assert view["runs"][0]["schedule_id"] == sid

    assert reports.tick() == 0  # waiting for its backoff: not tried again yet, and the week is not queued twice
    _q(db, "UPDATE pack_report_run SET next_attempt_at = now() - interval '1 second'")
    assert reports.tick() == 1
    run = _q(db, "SELECT * FROM pack_report_run", one=True)
    assert run["status"] == "done" and run["attempts"] == 2 and run["file_id"]
    assert _q(db, "SELECT count(*) AS n FROM pack_report_file", one=True)["n"] == 1
    assert _q(db, "SELECT count(*) AS n FROM pack_report_run", one=True)["n"] == 1


def test_a_weekly_report_out_of_attempts_stays_failed(reports, db, monkeypatch):
    _q(db, """INSERT INTO pack_report_schedule (tenant_id, owner_id, title, dashboards, weekday, hour, next_run_at)
              VALUES ('t1', 'u', 'Weekly', '["d"]', 0, 8, now() - interval '1 minute')""")
    monkeypatch.setattr(reports, "build_deck", lambda *a, **k: (_ for _ in ()).throw(RuntimeError("broken tile")))
    for _ in range(reports.MAX_ATTEMPTS):
        reports.tick()
        _q(db, "UPDATE pack_report_run SET next_attempt_at = now() - interval '1 second'")
    run = _q(db, "SELECT * FROM pack_report_run", one=True)
    assert run["status"] == "failed" and run["attempts"] == reports.MAX_ATTEMPTS and run["finished_at"]


def test_a_report_run_whose_process_stopped_is_taken_over(reports, db, monkeypatch):
    sid = _q(db, """INSERT INTO pack_report_schedule (tenant_id, owner_id, title, dashboards, weekday, hour, next_run_at)
                    VALUES ('t1', 'u', 'Weekly', '["d"]', 0, 8, now() + interval '1 day') RETURNING id""", one=True)["id"]
    _q(db, """INSERT INTO pack_report_run (schedule_id, tenant_id, owner_id, due_at, status, attempts, lease_until)
              VALUES (%s, 't1', 'u', now() - interval '1 hour', 'running', 1, now() - interval '1 minute')""", (sid,))
    monkeypatch.setattr(reports, "build_deck", lambda *a, **k: (b"pptx", 3))
    assert reports.tick() == 1
    assert _q(db, "SELECT status FROM pack_report_run", one=True)["status"] == "done"


# ----------------------------------------------------------------------------------------------- automation


@pytest.fixture
def automation(db: str, monkeypatch: pytest.MonkeyPatch):
    from auto_ontology.server.ecl_dashboard import automation as A
    from auto_ontology.server.ecl_dashboard import store

    real = store._dsn
    monkeypatch.setattr(store, "_dsn", lambda d: db if d == "ecl_narrator" else real(d))
    monkeypatch.setattr(store, "_ready", False)
    monkeypatch.setattr(A, "_ready", False)
    return A


def test_existing_duplicate_versions_are_kept_and_new_numbers_are_unique(automation, db):
    _q(db, """CREATE TABLE automation_report_version (
                id bigserial PRIMARY KEY, task_id bigint NOT NULL, schedule_id bigint, trigger_id bigint, version_no int NOT NULL,
                scope jsonb NOT NULL, lang text NOT NULL, as_of date, data_version text, instruction text NOT NULL DEFAULT '',
                content jsonb NOT NULL, created_at timestamptz NOT NULL DEFAULT now())""")
    for _ in range(2):  # two v1 of schedule 7, written by two schedulers before the index existed
        _q(db, "INSERT INTO automation_report_version (task_id, schedule_id, version_no, scope, lang, content) VALUES (1, 7, 1, '{}', 'en', '{}')")
    automation._ensure()
    rows = _q(db, "SELECT version_no, legacy_duplicate FROM automation_report_version ORDER BY id")
    assert [(r["version_no"], r["legacy_duplicate"]) for r in rows] == [(1, False), (1, True)]
    with pytest.raises(psycopg.errors.UniqueViolation):
        _q(db, "INSERT INTO automation_report_version (task_id, schedule_id, version_no, scope, lang, content) VALUES (2, 7, 1, '{}', 'en', '{}')")
    _q(db, "INSERT INTO automation_report_version (task_id, schedule_id, version_no, scope, lang, content) VALUES (2, 7, 2, '{}', 'en', '{}')")


def test_queueing_a_report_and_moving_the_schedule_are_one_transaction(automation, db, monkeypatch):
    automation._ensure()
    _q(db, """INSERT INTO automation_schedule (tenant_id, name, owner_id, next_run_at) VALUES ('t1', 'Weekly', 'u', now() - interval '1 minute')""")
    monkeypatch.setattr(automation, "_Labels", lambda t: SimpleNamespace(scope=lambda s: "scope"))
    real_audit = automation._audit
    crash = {"on": True}

    def audit(*a, **k):
        if crash["on"]:
            raise RuntimeError("process stopped")  # after the task was inserted, before the schedule moved
        return real_audit(*a, **k)

    monkeypatch.setattr(automation, "_audit", audit)
    with pytest.raises(RuntimeError):
        automation.queue_due(datetime.now(timezone.utc), {"t1": TENANT})
    assert _q(db, "SELECT count(*) AS n FROM automation_task", one=True)["n"] == 0
    assert _q(db, "SELECT next_run_at < now() AS due FROM automation_schedule", one=True)["due"]  # still due: nothing lost
    crash["on"] = False
    assert automation.queue_due(datetime.now(timezone.utc), {"t1": TENANT}) == 1
    assert automation.queue_due(datetime.now(timezone.utc), {"t1": TENANT}) == 0  # moved on: not queued twice
    assert _q(db, "SELECT count(*) AS n FROM automation_task", one=True)["n"] == 1
    assert _q(db, "SELECT count(*) AS n FROM automation_audit WHERE action='queued'", one=True)["n"] == 1


def test_an_interrupted_task_is_requeued_at_once_then_failed(automation, db):
    automation._ensure()
    tid = _q(db, """INSERT INTO automation_task (tenant_id, kind, owner_id, title, status, attempts, started_at)
                    VALUES ('t1', 'report', 'u', 'R', 'running', 1, now()) RETURNING id""", one=True)["id"]
    assert automation.reclaim() == {"requeued": 1, "failed": 0}  # no 20-minute wait
    assert _q(db, "SELECT status FROM automation_task WHERE id=%s", (tid,), one=True)["status"] == "queued"
    _q(db, "UPDATE automation_task SET status='running', attempts=%s WHERE id=%s", (automation.MAX_TASK_ATTEMPTS, tid))
    assert automation.reclaim() == {"requeued": 0, "failed": 1}
    assert _q(db, "SELECT status FROM automation_task WHERE id=%s", (tid,), one=True)["status"] == "failed"


def test_each_worker_starts_once_and_stops_on_shutdown(monkeypatch):
    """start() from the lifespan starts one thread; stop() ends it (the loops wait on a stop event)."""
    from auto_ontology.server.ecl_dashboard import agent_tasks, automation
    from auto_ontology.server.packs import designed, refresh, reports
    from auto_ontology.server.predict import explain

    pairs = [(refresh, refresh.start, refresh.stop), (designed, designed.start_worker, designed.stop_worker),
             (reports, reports.start_scheduler, reports.stop_scheduler), (explain, explain.start, explain.stop),
             (automation, automation.start, automation.stop), (agent_tasks, agent_tasks.start, agent_tasks.stop)]
    for env in ("AI_REFRESH", "DESIGNED_DECKS", "PACK_REPORT_SCHEDULER", "PREDICT_EXPLAIN", "ECL_AUTOMATION_SCHEDULER",
                "ECL_AGENT_TASKS_WORKER"):
        monkeypatch.setenv(env, "1")
    for mod, start, stop in pairs:
        monkeypatch.setattr(mod, "tick", lambda: None)
        monkeypatch.setattr(mod, "reclaim", lambda *a, **k: 0, raising=False)
        monkeypatch.setattr(mod, "backfill", lambda: 0, raising=False)
        start()
        thread = mod._thread
        start()  # a second start is a no-op
        assert mod._thread is thread and thread.is_alive()
        stop()
        thread.join(3)
        assert not thread.is_alive() and mod._thread is None
