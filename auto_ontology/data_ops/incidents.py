"""Data incidents (owner, 20 Nov 2026, the third gap of the Data operations review: "a failed or late pipeline, a failed
finance check or a changed certification opens an incident with an owner, severity and status").

An incident is one occurrence of a signal, never a guess: a pipeline that fails or is blocked (from its first failed run
until a run succeeds: one incident however often it fails again), a pipeline later than its cadence (its due time), an
entity's month whose finance checks failed (the month and which checks) or whose figures moved after certification (the
month and the certified fingerprint; every certified month of the last year is watched). The sweep (``data_operations.sweep_incidents``, hourly
from the daily-feed worker and when someone opens Incidents) opens one incident per occurrence — the occurrence's key is
unique, so the same failure never opens twice, and a resolved one does not come back — and notes on an open incident
when its signal has cleared. People do the rest: assign an owner, acknowledge, resolve (with what was done), or close as
expected (with why). Severity follows the signal: High for a failed or blocked run, a failed finance check or figures
changed after certification; Medium for a late pipeline. Every change is an event (``data_incident_event``,
append-only); the incident row keeps the current state.
"""

from __future__ import annotations

from typing import Any

from auto_ontology.data_ops.db import connect

DDL = """
CREATE TABLE IF NOT EXISTS data_incident (
    tenant_id text NOT NULL, incident_id bigserial PRIMARY KEY, kind text NOT NULL, subject text NOT NULL,
    title text NOT NULL, detail text NOT NULL, severity text NOT NULL, signal_key text NOT NULL,
    status text NOT NULL DEFAULT 'open', owner text, opened_at timestamptz NOT NULL DEFAULT now(),
    closed_at timestamptz, signal_cleared_at timestamptz, UNIQUE (tenant_id, signal_key));
CREATE TABLE IF NOT EXISTS data_incident_event (
    id bigserial PRIMARY KEY, incident_id bigint NOT NULL REFERENCES data_incident, at timestamptz NOT NULL DEFAULT now(),
    by_user text, action text NOT NULL, note text);
CREATE OR REPLACE FUNCTION data_incident_event_append_only() RETURNS trigger LANGUAGE plpgsql AS $$
BEGIN RAISE EXCEPTION 'data_incident_event is append-only'; END $$;
DROP TRIGGER IF EXISTS data_incident_event_no_change ON data_incident_event;
CREATE TRIGGER data_incident_event_no_change BEFORE UPDATE OR DELETE ON data_incident_event
    FOR EACH ROW EXECUTE FUNCTION data_incident_event_append_only();
"""
STATUSES = ("open", "acknowledged", "resolved", "expected")
CLOSED = ("resolved", "expected")


_ready = False


def ensure() -> None:
    """The tables, once per process (the DDL replaces the trigger: not on every call)."""
    global _ready
    if _ready:
        return
    with connect("platform_store") as c:
        c.execute(DDL)
    _ready = True


def sync(
    tenant_id: str, signals: list[dict[str, Any]], checked: list[str] | None = None
) -> dict[str, int]:
    """Open an incident for each signal not seen before; note "signal cleared" on open incidents whose signal is gone —
    only for the incident kinds in ``checked`` (a kind whose signals could not be read is not taken for cleared).
    A signal: kind, subject, title, detail, severity, signal_key, owner (or None)."""
    ensure()
    opened = cleared = 0
    keys = {s["signal_key"] for s in signals}
    with connect("platform_store") as c:
        for s in signals:
            row = c.execute(
                """INSERT INTO data_incident (tenant_id, kind, subject, title, detail, severity, signal_key, owner)
                   VALUES (%s, %s, %s, %s, %s, %s, %s, %s) ON CONFLICT (tenant_id, signal_key) DO NOTHING
                   RETURNING incident_id""",
                (
                    tenant_id,
                    s["kind"],
                    s["subject"],
                    s["title"],
                    s["detail"],
                    s["severity"],
                    s["signal_key"],
                    s.get("owner"),
                ),
            ).fetchone()
            if row:
                c.execute(
                    "INSERT INTO data_incident_event (incident_id, action, note) VALUES (%s, 'opened', %s)",
                    (row["incident_id"], s["detail"]),
                )
                opened += 1
        for r in c.execute(
            "SELECT incident_id, signal_key FROM data_incident WHERE tenant_id = %s AND status NOT IN "
            "('resolved', 'expected') AND signal_cleared_at IS NULL AND (%s::text[] IS NULL OR kind = ANY(%s::text[]))",
            (tenant_id, checked, checked),
        ).fetchall():
            if r["signal_key"] not in keys:
                c.execute(
                    "UPDATE data_incident SET signal_cleared_at = now() WHERE incident_id = %s",
                    (r["incident_id"],),
                )
                c.execute(
                    "INSERT INTO data_incident_event (incident_id, action, note) VALUES (%s, 'signal cleared', "
                    "'the signal is no longer present; a person resolves the incident')",
                    (r["incident_id"],),
                )
                cleared += 1
    return {"opened": opened, "cleared": cleared}


def listing(tenant_id: str) -> list[dict[str, Any]]:
    ensure()
    with connect("platform_store") as c:
        rows = c.execute(
            "SELECT * FROM data_incident WHERE tenant_id = %s ORDER BY (status IN ('resolved', 'expected')),"
            " opened_at DESC LIMIT 200",
            (tenant_id,),
        ).fetchall()
        events = c.execute(
            "SELECT e.* FROM data_incident_event e JOIN data_incident i USING (incident_id) WHERE i.tenant_id = %s "
            "ORDER BY e.at",
            (tenant_id,),
        ).fetchall()
    by: dict[int, list] = {}
    for e in events:
        by.setdefault(e["incident_id"], []).append(e)
    return [{**r, "events": by.get(r["incident_id"], [])} for r in rows]


def act(
    tenant_id: str,
    incident_id: int,
    action: str,
    by_user: str,
    note: str | None = None,
    owner: str | None = None,
) -> None:
    """A person's action: assign (owner), acknowledge, resolve (note: what was done), expected (note: why)."""
    note = (note or "").strip()
    with connect("platform_store") as c:
        row = c.execute(
            "SELECT status FROM data_incident WHERE tenant_id = %s AND incident_id = %s",
            (tenant_id, incident_id),
        ).fetchone()
        if row is None:
            raise LookupError("No such incident")
        if action == "assign":
            if not owner:
                raise ValueError("Name the owner.")
            c.execute(
                "UPDATE data_incident SET owner = %s WHERE incident_id = %s",
                (owner, incident_id),
            )
        elif action == "acknowledge":
            if row["status"] != "open":
                raise ValueError("Only an open incident is acknowledged.")
            c.execute(
                "UPDATE data_incident SET status = 'acknowledged' WHERE incident_id = %s",
                (incident_id,),
            )
        elif action in ("resolve", "expected"):
            if row["status"] in CLOSED:
                raise ValueError("The incident is closed already.")
            if len(note) < 8:
                raise ValueError(
                    "Say what was done (resolved) or why it is expected (at least 8 characters)."
                )
            c.execute(
                "UPDATE data_incident SET status = %s, closed_at = now() WHERE incident_id = %s",
                ("resolved" if action == "resolve" else "expected", incident_id),
            )
        else:
            raise ValueError("Assign, acknowledge, resolve or expected.")
        c.execute(
            "INSERT INTO data_incident_event (incident_id, by_user, action, note) VALUES (%s, %s, %s, %s)",
            (
                incident_id,
                by_user,
                {
                    "assign": "assigned",
                    "acknowledge": "acknowledged",
                    "resolve": "resolved",
                    "expected": "closed as expected",
                }[action],
                owner if action == "assign" else note or None,
            ),
        )
