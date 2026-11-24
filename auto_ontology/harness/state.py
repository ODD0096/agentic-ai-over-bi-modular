"""Where the gateway keeps what must outlive one call: chat turns, their call budgets, the organisation's running-call
slots and propose idempotency (spec 2.1, H2/H3).

Two implementations of one interface:

- :class:`MemoryState` — one process (tests, and the fallback when the harness store cannot be reached);
- :class:`PostgresState` — tables in the harness schema, so a turn opened by the chat route is seen by the chat worker
  subprocess and by any other server, a slot taken on one server counts on all of them, and every row expires: a
  crashed process cannot hold a slot or keep a turn open beyond its lease.

Keys are ``(tenant, user, turn)`` for turns and ``(tenant, user, capability, key)`` for idempotency. Nothing here
stores a payload beyond the turn's invocation (origin, basis, times) and a completed propose result.
"""

from __future__ import annotations

import dataclasses
import json
import threading
import uuid
from collections import OrderedDict
from typing import Any, Literal, Protocol

from auto_ontology.harness.contracts import Invocation

TurnKey = tuple[str, str, str]
IdemKey = tuple[str, str, str, str]
Claim = Literal["new", "running", "done"]


@dataclasses.dataclass(frozen=True)
class TurnRecord:
    invocation: Invocation
    conversation_id: str | None
    calls_used: int


class GatewayState(Protocol):
    def put_turn(
        self, key: TurnKey, invocation: Invocation, conversation_id: str | None, *, ttl_s: float, max_open_per_user: int
    ) -> None: ...

    def get_turn(self, key: TurnKey) -> TurnRecord | None: ...

    def take_turn_call(self, key: TurnKey, max_calls: int) -> bool: ...

    def drop_turn(self, key: TurnKey) -> bool: ...

    def acquire_slot(self, tenant_id: str, max_running: int, lease_s: float) -> str | None: ...

    def release_slot(self, tenant_id: str, token: str) -> None: ...

    def running(self, tenant_id: str) -> int: ...

    def idem_claim(self, key: IdemKey, input_hash: str, lease_s: float) -> tuple[Claim, str | None, Any]: ...

    def idem_finish(self, key: IdemKey, result: Any) -> None: ...

    def idem_abandon(self, key: IdemKey) -> None: ...


def _invocation_json(inv: Invocation) -> str:
    return json.dumps(dataclasses.asdict(inv))


def _invocation(raw: Any) -> Invocation:
    data = raw if isinstance(raw, dict) else json.loads(raw)
    return Invocation(**{f.name: data[f.name] for f in dataclasses.fields(Invocation) if f.name in data})


# --------------------------------------------------------------------------- one process


class MemoryState:
    def __init__(self, *, max_turns: int = 10_000, max_idem: int = 10_000) -> None:
        self._lock = threading.Lock()
        self._turns: OrderedDict[TurnKey, list[Any]] = OrderedDict()  # key -> [invocation, conversation, calls]
        self._slots: dict[str, set[str]] = {}
        self._idem: OrderedDict[IdemKey, tuple[str, str, Any]] = OrderedDict()  # key -> (hash, status, result)
        self._max_turns = max_turns
        self._max_idem = max_idem

    def put_turn(self, key, invocation, conversation_id, *, ttl_s, max_open_per_user):  # noqa: ANN001, ANN201, ARG002
        with self._lock:
            mine = [k for k in self._turns if k[0] == key[0] and k[1] == key[1]]
            for k in mine:
                if self._turns[k][1] == conversation_id:
                    self._turns.pop(k)
            mine = [k for k in mine if k in self._turns]
            while len(mine) >= max_open_per_user:
                self._turns.pop(mine.pop(0), None)
            self._turns[key] = [invocation, conversation_id, 0]
            while len(self._turns) > self._max_turns:
                self._turns.popitem(last=False)

    def get_turn(self, key):  # noqa: ANN001, ANN201
        with self._lock:
            row = self._turns.get(key)
            return None if row is None else TurnRecord(row[0], row[1], row[2])

    def take_turn_call(self, key, max_calls):  # noqa: ANN001, ANN201
        with self._lock:
            row = self._turns.get(key)
            if row is None or row[2] >= max_calls:
                return False
            row[2] += 1
            return True

    def drop_turn(self, key):  # noqa: ANN001, ANN201
        with self._lock:
            return self._turns.pop(key, None) is not None

    def acquire_slot(self, tenant_id, max_running, lease_s):  # noqa: ANN001, ANN201, ARG002
        with self._lock:
            held = self._slots.setdefault(tenant_id, set())
            if len(held) >= max_running:
                return None
            token = uuid.uuid4().hex
            held.add(token)
            return token

    def release_slot(self, tenant_id, token):  # noqa: ANN001, ANN201
        with self._lock:
            self._slots.get(tenant_id, set()).discard(token)

    def running(self, tenant_id):  # noqa: ANN001, ANN201
        with self._lock:
            return len(self._slots.get(tenant_id, ()))

    def idem_claim(self, key, input_hash, lease_s):  # noqa: ANN001, ANN201, ARG002
        with self._lock:
            row = self._idem.get(key)
            if row is None:
                self._idem[key] = (input_hash, "running", None)
                while len(self._idem) > self._max_idem:
                    self._idem.popitem(last=False)
                return "new", None, None
            return ("running" if row[1] == "running" else "done"), row[0], row[2]

    def idem_finish(self, key, result):  # noqa: ANN001, ANN201
        with self._lock:
            row = self._idem.get(key)
            if row is not None:
                self._idem[key] = (row[0], "done", result)

    def idem_abandon(self, key):  # noqa: ANN001, ANN201
        with self._lock:
            row = self._idem.get(key)
            if row is not None and row[1] == "running":
                self._idem.pop(key, None)


# --------------------------------------------------------------------------- shared (Postgres)

_DDL = """
CREATE SCHEMA IF NOT EXISTS {s};
CREATE TABLE IF NOT EXISTS {s}.turn (
    tenant_id text NOT NULL,
    user_id text NOT NULL,
    turn_id text NOT NULL,
    conversation_id text,
    invocation jsonb NOT NULL,
    calls_used integer NOT NULL DEFAULT 0,
    opened_at timestamptz NOT NULL DEFAULT now(),
    expires_at timestamptz NOT NULL,
    PRIMARY KEY (tenant_id, user_id, turn_id)
);
CREATE INDEX IF NOT EXISTS turn_expires ON {s}.turn (expires_at);
CREATE TABLE IF NOT EXISTS {s}.slot_lease (
    token text PRIMARY KEY,
    tenant_id text NOT NULL,
    acquired_at timestamptz NOT NULL DEFAULT now(),
    expires_at timestamptz NOT NULL
);
CREATE INDEX IF NOT EXISTS slot_lease_tenant ON {s}.slot_lease (tenant_id, expires_at);
CREATE TABLE IF NOT EXISTS {s}.idempotency (
    tenant_id text NOT NULL,
    user_id text NOT NULL,
    capability_id text NOT NULL,
    idem_key text NOT NULL,
    input_hash text NOT NULL,
    status text NOT NULL,
    result jsonb,
    created_at timestamptz NOT NULL DEFAULT now(),
    expires_at timestamptz NOT NULL,
    PRIMARY KEY (tenant_id, user_id, capability_id, idem_key)
);
CREATE INDEX IF NOT EXISTS idempotency_expires ON {s}.idempotency (expires_at);
"""

# a completed propose result is replayed for a day; a 'running' marker lives as long as the call's lease
IDEM_KEEP_S = 86_400


class PostgresState:
    """The shared state in the harness schema (``harness_rag`` unless ``FRONTIER_HARNESS_RAG_SCHEMA`` says otherwise)."""

    def __init__(self) -> None:
        from auto_ontology.harness.rag import store  # noqa: PLC0415

        self._store = store
        store.ensure_state(_DDL)

    def _t(self, name: str) -> Any:
        return self._store.q(name)

    def _conn(self) -> Any:
        return self._store.pooled()

    def put_turn(self, key, invocation, conversation_id, *, ttl_s, max_open_per_user):  # noqa: ANN001, ANN201
        tenant, user, turn = key
        t = self._t("turn")
        with self._conn() as conn, conn.transaction():
            conn.execute("SELECT pg_advisory_xact_lock(hashtext(%s))", (f"harness-turn:{tenant}:{user}",))
            conn.execute(
                self._store.sql.SQL("DELETE FROM {} WHERE expires_at < now()").format(t)
            )
            if conversation_id is not None:
                conn.execute(
                    self._store.sql.SQL(
                        "DELETE FROM {} WHERE tenant_id = %s AND user_id = %s AND conversation_id = %s"
                    ).format(t),
                    (tenant, user, conversation_id),
                )
            open_ids = [
                r[0]
                for r in conn.execute(
                    self._store.sql.SQL(
                        "SELECT turn_id FROM {} WHERE tenant_id = %s AND user_id = %s ORDER BY opened_at, turn_id"
                    ).format(t),
                    (tenant, user),
                ).fetchall()
            ]
            excess = len(open_ids) - max_open_per_user + 1
            if excess > 0:
                conn.execute(
                    self._store.sql.SQL(
                        "DELETE FROM {} WHERE tenant_id = %s AND user_id = %s AND turn_id = ANY(%s)"
                    ).format(t),
                    (tenant, user, open_ids[:excess]),
                )
            conn.execute(
                self._store.sql.SQL(
                    "INSERT INTO {} (tenant_id, user_id, turn_id, conversation_id, invocation, expires_at) "
                    "VALUES (%s, %s, %s, %s, %s::jsonb, now() + make_interval(secs => %s))"
                ).format(t),
                (tenant, user, turn, conversation_id, _invocation_json(invocation), float(ttl_s)),
            )

    def get_turn(self, key):  # noqa: ANN001, ANN201
        with self._conn() as conn:
            row = conn.execute(
                self._store.sql.SQL(
                    "SELECT invocation, conversation_id, calls_used FROM {} "
                    "WHERE tenant_id = %s AND user_id = %s AND turn_id = %s AND expires_at >= now()"
                ).format(self._t("turn")),
                key,
            ).fetchone()
        return None if row is None else TurnRecord(_invocation(row[0]), row[1], int(row[2]))

    def take_turn_call(self, key, max_calls):  # noqa: ANN001, ANN201
        with self._conn() as conn:
            row = conn.execute(
                self._store.sql.SQL(
                    "UPDATE {} SET calls_used = calls_used + 1 "
                    "WHERE tenant_id = %s AND user_id = %s AND turn_id = %s AND expires_at >= now() "
                    "AND calls_used < %s RETURNING calls_used"
                ).format(self._t("turn")),
                (*key, max_calls),
            ).fetchone()
        return row is not None

    def drop_turn(self, key):  # noqa: ANN001, ANN201
        with self._conn() as conn:
            cur = conn.execute(
                self._store.sql.SQL(
                    "DELETE FROM {} WHERE tenant_id = %s AND user_id = %s AND turn_id = %s"
                ).format(self._t("turn")),
                key,
            )
            return cur.rowcount > 0

    def acquire_slot(self, tenant_id, max_running, lease_s):  # noqa: ANN001, ANN201
        t = self._t("slot_lease")
        token = uuid.uuid4().hex
        with self._conn() as conn, conn.transaction():
            conn.execute("SELECT pg_advisory_xact_lock(hashtext(%s))", (f"harness-slot:{tenant_id}",))
            conn.execute(
                self._store.sql.SQL("DELETE FROM {} WHERE tenant_id = %s AND expires_at < now()").format(t),
                (tenant_id,),
            )
            held = conn.execute(
                self._store.sql.SQL("SELECT count(*) FROM {} WHERE tenant_id = %s").format(t), (tenant_id,)
            ).fetchone()[0]
            if held >= max_running:
                return None
            conn.execute(
                self._store.sql.SQL(
                    "INSERT INTO {} (token, tenant_id, expires_at) VALUES (%s, %s, now() + make_interval(secs => %s))"
                ).format(t),
                (token, tenant_id, float(lease_s)),
            )
        return token

    def release_slot(self, tenant_id, token):  # noqa: ANN001, ANN201
        with self._conn() as conn:
            conn.execute(
                self._store.sql.SQL("DELETE FROM {} WHERE tenant_id = %s AND token = %s").format(
                    self._t("slot_lease")
                ),
                (tenant_id, token),
            )

    def running(self, tenant_id):  # noqa: ANN001, ANN201
        with self._conn() as conn:
            return int(
                conn.execute(
                    self._store.sql.SQL(
                        "SELECT count(*) FROM {} WHERE tenant_id = %s AND expires_at >= now()"
                    ).format(self._t("slot_lease")),
                    (tenant_id,),
                ).fetchone()[0]
            )

    def idem_claim(self, key, input_hash, lease_s):  # noqa: ANN001, ANN201
        t = self._t("idempotency")
        with self._conn() as conn, conn.transaction():
            conn.execute(
                self._store.sql.SQL(
                    "DELETE FROM {} WHERE tenant_id = %s AND user_id = %s AND capability_id = %s AND idem_key = %s "
                    "AND expires_at < now()"
                ).format(t),
                key,
            )
            inserted = conn.execute(
                self._store.sql.SQL(
                    "INSERT INTO {} (tenant_id, user_id, capability_id, idem_key, input_hash, status, expires_at) "
                    "VALUES (%s, %s, %s, %s, %s, 'running', now() + make_interval(secs => %s)) "
                    "ON CONFLICT DO NOTHING RETURNING 1"
                ).format(t),
                (*key, input_hash, float(lease_s)),
            ).fetchone()
            if inserted:
                return "new", None, None
            row = conn.execute(
                self._store.sql.SQL(
                    "SELECT input_hash, status, result FROM {} "
                    "WHERE tenant_id = %s AND user_id = %s AND capability_id = %s AND idem_key = %s"
                ).format(t),
                key,
            ).fetchone()
        if row is None:  # expired between the two statements: the caller may try again
            return "running", None, None
        return ("running" if row[1] == "running" else "done"), row[0], row[2]

    def idem_finish(self, key, result):  # noqa: ANN001, ANN201
        with self._conn() as conn:
            conn.execute(
                self._store.sql.SQL(
                    "UPDATE {} SET status = 'done', result = %s::jsonb, expires_at = now() + make_interval(secs => %s) "
                    "WHERE tenant_id = %s AND user_id = %s AND capability_id = %s AND idem_key = %s"
                ).format(self._t("idempotency")),
                (json.dumps(result, default=str), float(IDEM_KEEP_S), *key),
            )

    def idem_abandon(self, key):  # noqa: ANN001, ANN201
        with self._conn() as conn:
            conn.execute(
                self._store.sql.SQL(
                    "DELETE FROM {} WHERE tenant_id = %s AND user_id = %s AND capability_id = %s AND idem_key = %s "
                    "AND status = 'running'"
                ).format(self._t("idempotency")),
                key,
            )

