"""Relative periods resolve against the organisation's data as-of date, a window after the data is never shown as
zeros, and "create a deck on last week's numbers" answers the question and links its PowerPoint deck."""

from __future__ import annotations

import io
import json
import threading
import uuid
import zipfile
from datetime import date
from types import SimpleNamespace
from typing import Any, Iterator

import pytest

from auto_ontology.server.chat import export, periods

AZIRRA = date(2026, 10, 31)  # demo_mena_energy_001: the dashboards' as-of date
SAHRA = date(2026, 11, 30)  # sahra_gulf_bank (mena_ecl): month-end snapshot data


# --------------------------------------------------------------------------- (a) relative periods


@pytest.mark.parametrize(
    "asof, question, start, end, label",
    [
        (AZIRRA, "create a deck for me on last weeks numbers", date(2026, 10, 25), AZIRRA, "Last week of data: 25–31 Oct 2026"),
        (AZIRRA, "de cijfers van vorige week", date(2026, 10, 25), AZIRRA, "Last week of data: 25–31 Oct 2026"),
        (AZIRRA, "production last month", date(2026, 10, 1), AZIRRA, "1–31 Oct 2026"),
        (AZIRRA, "revenue this quarter", date(2026, 10, 1), AZIRRA, "Quarter to date of the data (Q4 2026): 1–31 Oct 2026"),
        (AZIRRA, "what happened yesterday", AZIRRA, AZIRRA, "Last day of data: 31 Oct 2026"),
        (AZIRRA, "YTD gas output", date(2026, 1, 1), AZIRRA, "1 Jan – 31 Oct 2026"),
        (SAHRA, "ECL last week", date(2026, 11, 24), SAHRA, "Last week of data: 24–30 Nov 2026"),
        (SAHRA, "stage 2 exposure last month", date(2026, 11, 1), SAHRA, "1–30 Nov 2026"),
        (SAHRA, "write-offs last quarter", date(2026, 7, 1), date(2026, 9, 30), "Q3 2026"),
        (SAHRA, "ECL YTD", date(2026, 1, 1), SAHRA, "1 Jan – 30 Nov 2026"),
    ],
)
def test_relative_periods_resolve_against_the_data_asof(
    asof: date, question: str, start: date, end: date, label: str
) -> None:
    p = periods.resolve(question, asof)
    assert p is not None and (p.start, p.end) == (start, end)
    assert label in periods.note(p, asof, "en")
    rule = periods.evidence(p, asof)
    assert start.isoformat() in rule and end.isoformat() in rule and "CURRENT_DATE" in rule


def test_dutch_note_and_no_period() -> None:
    p = periods.resolve("de cijfers van vorige week", AZIRRA)
    assert p is not None
    assert periods.note(p, AZIRRA, "nl").startswith("*Laatste week met data: 25–31 okt 2026*")
    assert periods.resolve("total ECL per stage", SAHRA) is None
    assert periods.resolve("last week", None) is None  # no as-of date: the question runs as before


@pytest.mark.parametrize("tenant_id, db, asof", [("demo_mena_energy_001", "demo_mena_energy_001", AZIRRA),
                                                 ("sahra_gulf_bank", "mena_ecl", SAHRA)])  # fmt: skip
def test_asof_is_the_dashboards_asof_per_tenant(
    monkeypatch: pytest.MonkeyPatch, tenant_id: str, db: str, asof: date
) -> None:
    from auto_ontology.server import tenancy
    from auto_ontology.server.packs import dashboards

    periods._cache.clear()
    tenant = SimpleNamespace(tenant_id=tenant_id, catalog_database=db)
    monkeypatch.setattr(tenancy, "for_user", lambda uid: tenant)
    monkeypatch.setattr(dashboards, "pack_for", lambda t: {"asof_sql": f"SELECT asof FROM {t.catalog_database}"})
    monkeypatch.setattr(dashboards, "_asof", lambda t, pack: asof)
    assert periods.asof_for("u1") == asof
    periods._cache.clear()


# --------------------------------------------------------------------------- (b) a window after the data


def test_named_period_after_the_data_is_not_queried() -> None:
    hit = periods.explicit_after("production in November 2026", AZIRRA)
    assert hit is not None
    text = periods.after_data_reply(hit[0], hit[1], AZIRRA, "en")
    assert "31 Oct 2026" in text and "November 2026" in text and "1–31 Oct 2026" in text
    assert periods.explicit_after("production in October 2026", AZIRRA) is None
    assert periods.explicit_after("production in Q4 2026", AZIRRA) is None  # the quarter has October
    assert periods.explicit_after("ECL in November 2026", SAHRA) is None


ZEROS = [json.dumps([{"oil_bbl": 0, "gas_mscf": 0, "water_bbl": 0, "energy_mwh": 0}])]


def test_zeros_from_a_window_after_the_data_are_flagged() -> None:
    now_sql = "SELECT SUM(oil) FROM p WHERE d >= CURRENT_DATE - INTERVAL '7 days'"
    assert periods.window_after_data(now_sql, ZEROS, AZIRRA, today=date(2026, 11, 10))
    lit_sql = "SELECT SUM(oil) FROM p WHERE d BETWEEN DATE '2026-11-01' AND DATE '2026-11-07'"
    assert periods.window_after_data(lit_sql, ZEROS, AZIRRA, today=date(2026, 11, 10))
    inside = "SELECT SUM(oil) FROM p WHERE d BETWEEN DATE '2026-10-25' AND DATE '2026-10-31'"
    assert not periods.window_after_data(inside, ZEROS, AZIRRA, today=date(2026, 11, 10))  # real zeros stay
    real = [json.dumps([{"oil_bbl": 1250.5, "gas_mscf": 0}])]
    assert not periods.window_after_data(now_sql, real, AZIRRA, today=date(2026, 11, 10))


# --------------------------------------------------------------------------- the pump on an answer


def _slot(**kw: Any):  # noqa: ANN202
    from auto_ontology.server.chat import router

    class _W:
        def __init__(self, events: list[dict[str, Any]]) -> None:
            self._events = events

        def events(self) -> Iterator[dict[str, Any]]:
            return iter(self._events)

    events = kw.pop("events")
    slot = router._Slot(
        key="u1:c", worker=_W(events), user_id="u1", conversation_id=kw.pop("cid", uuid.uuid4()),  # type: ignore[arg-type]
        analytics_id="a1", question="q", client_alive=threading.Event(), cancelled=threading.Event(),
        released=threading.Event(), **kw,
    )  # fmt: skip
    return slot


@pytest.fixture(name="pump")
def pump_fixture(monkeypatch: pytest.MonkeyPatch) -> list[dict[str, Any]]:
    from auto_ontology.server.chat import router

    saved: list[dict[str, Any]] = []
    monkeypatch.setattr(router, "persist_assistant_result", lambda **kw: saved.append(kw))
    monkeypatch.setattr(router, "_build_charts_event", lambda *_a: None)
    monkeypatch.setattr(router, "_release", lambda _s: None)
    return saved


def test_pump_never_shows_zeros_from_after_the_data(pump: list[dict[str, Any]]) -> None:
    from auto_ontology.server.chat import router

    sql = "SELECT SUM(oil) FROM p WHERE d >= CURRENT_DATE - 7"
    slot = _slot(
        events=[{"type": "result", "answer": {"response": "Last week shows 0 bbl of oil.", "sql_code": sql,
                                              "sql_response_from_db": ZEROS}}],
        tools_lang="en", asof=AZIRRA,
    )  # fmt: skip
    router._pump(slot)
    ans = slot.buffer[-1]["answer"]
    assert "0 bbl" not in ans["response"] and "The data runs to *31 Oct 2026*" in ans["response"]
    assert ans["sql_response_from_db"] is None  # no zero tiles
    assert "not real zeros" in pump[0]["response"]


def test_pump_states_the_period_used(pump: list[dict[str, Any]]) -> None:
    from auto_ontology.server.chat import router

    p = periods.resolve("last week", AZIRRA)
    assert p is not None
    slot = _slot(
        events=[{"type": "result", "answer": {"response": "Oil was 1,250 bbl.", "sql_code": "SELECT 1",
                                              "sql_response_from_db": [json.dumps([{"oil_bbl": 1250}])]}}],
        tools_lang="en", asof=AZIRRA, period_note=periods.note(p, AZIRRA, "en"),
    )  # fmt: skip
    router._pump(slot)
    text = slot.buffer[-1]["answer"]["response"]
    assert text.startswith("*Last week of data: 25–31 Oct 2026*") and "Oil was 1,250 bbl." in text


# --------------------------------------------------------------------------- (c) a deck on last week's numbers


@pytest.mark.parametrize(
    "message, topic",
    [
        ("create a deck for me on last weeks numbers", "last weeks numbers"),
        ("maak een deck van de cijfers van vorige week", "de cijfers van vorige week"),
        ("Make a presentation about production last month, please", "production last month"),
        ("maak een powerpoint over de omzet van dit kwartaal", "de omzet van dit kwartaal"),
    ],
)
def test_deck_requests_carry_their_data_question(message: str, topic: str) -> None:
    assert export.deck_request(message) == topic


@pytest.mark.parametrize(
    "message",
    ["maak er een powerpoint van", "export this as slides", "make a powerpoint of this conversation",
     "kun je dit als PowerPoint presentatie exporteren", "how many loans per stage", ""],
)  # fmt: skip
def test_conversation_exports_are_not_deck_requests(message: str) -> None:
    assert export.deck_request(message) is None


def _client(monkeypatch: pytest.MonkeyPatch):  # noqa: ANN202
    monkeypatch.setattr("auto_ontology.utils.llm_invoke.get_llm_client", lambda *a, **k: None)
    monkeypatch.setattr("auto_ontology.utils.llm_invoke.get_non_reasoning_llm_client", lambda *a, **k: None)
    from fastapi import FastAPI
    from fastapi.testclient import TestClient

    from auto_ontology.server.chat import router as chat_router

    app = FastAPI()
    app.include_router(chat_router.router, prefix="/api")
    return TestClient(app), chat_router


def _frames(text: str) -> list[dict[str, Any]]:
    return [json.loads(line[6:]) for line in text.splitlines() if line.startswith("data: {")]


ANSWER_ROWS = [{"oil_bbl": 1250.5, "gas_mscf": 3400, "water_bbl": 210, "energy_mwh": 96}]


def _agent_path(monkeypatch: pytest.MonkeyPatch, chat_router: Any, asof: date) -> dict[str, Any]:
    """The agent path with a fake worker that answers from rows; returns what the worker was asked."""
    from auto_ontology.server.chat import sql_turn, tools
    from auto_ontology.server import tenancy

    asked: dict[str, Any] = {}

    class _Worker:
        def submit(self, question: str, **kw: Any) -> None:
            asked.update(question=question, **kw)

        def events(self) -> Iterator[dict[str, Any]]:
            yield {"type": "sql", "sql": "SELECT 1"}
            yield {"type": "result", "answer": {
                "response": "Oil was 1,250.5 bbl, gas 3,400 mscf, water 210 bbl and 96 MWh consumed.",
                "sql_code": "SELECT SUM(oil) FROM p WHERE d BETWEEN DATE '2026-10-25' AND DATE '2026-10-31'",
                "sql_response_from_db": [json.dumps(ANSWER_ROWS)]}}  # fmt: skip

    monkeypatch.setattr(tools, "saved", lambda uid: [])
    monkeypatch.setattr(tools, "check", lambda uid, t: t)
    monkeypatch.setattr(tools, "availability", lambda uid, lang="en": [
        {"id": i, "title": i, "available": True, "reason": ""} for i in tools.IDS])  # fmt: skip
    monkeypatch.setattr(tools, "powerpoint_allowed", lambda uid: True)
    monkeypatch.setattr(sql_turn, "previous_answer_used_sql", lambda cid, uid: False)
    monkeypatch.setattr(sql_turn, "SqlLedger", lambda *a: None)
    monkeypatch.setattr(periods, "asof_for", lambda uid: asof)
    monkeypatch.setattr(chat_router, "semantic_layer_calculated", lambda: True)
    monkeypatch.setattr(chat_router, "_resolve_chat_target_db", lambda t: None)
    monkeypatch.setattr(tenancy, "tenant_database", lambda uid, t: "demo_mena_energy_001")
    monkeypatch.setattr(chat_router, "get_pool", lambda: SimpleNamespace(acquire=_Worker, return_alive=lambda w: None))
    monkeypatch.setattr(chat_router, "_release", lambda s: None)
    monkeypatch.setattr(chat_router, "_build_charts_event", lambda *_a: None)
    monkeypatch.setattr(chat_router, "prepare_conversation", lambda **kw: SimpleNamespace(history=[], analytics_id="a1"))
    monkeypatch.setattr(chat_router, "persist_assistant_result", lambda **kw: asked.setdefault("saved", []).append(kw))
    return asked


@pytest.mark.parametrize(
    "message, lang, topic, note, link_text",
    [
        ("create a deck for me on last weeks numbers", "en", "last weeks numbers",
         "*Last week of data: 25–31 Oct 2026*", "Download the PowerPoint file"),
        ("maak een deck van de cijfers van vorige week", "nl", "de cijfers van vorige week",
         "*Laatste week met data: 25–31 okt 2026*", "Download het PowerPoint-bestand"),
    ],
)  # fmt: skip
def test_a_deck_request_answers_then_links_the_deck(
    monkeypatch: pytest.MonkeyPatch, message: str, lang: str, topic: str, note: str, link_text: str
) -> None:
    client, chat_router = _client(monkeypatch)
    asked = _agent_path(monkeypatch, chat_router, AZIRRA)
    cid = uuid.uuid4()
    # the conversation as stored once the answer is in: the question and the agent's answer with its rows
    stored: list[dict[str, Any]] = [{"role": "user", "content": message, "sql_code": None, "sql_response": None}]
    monkeypatch.setattr(export, "load", lambda c, u: ("Conversation", stored))
    r = client.post(
        "/api/chat/completions",
        headers={"x-auto-ontology-user-id": "u1"},
        json={"question": message, "conversation_id": str(cid)},
    )
    assert r.status_code == 200
    result = [f for f in _frames(r.text) if f["type"] == "result"][-1]["answer"]["response"]
    # the SQL agent got the person's own data question, with the period resolved against the data (not today)
    assert asked["question"] == topic
    assert "2026-10-25" in asked["evidence"] and "2026-10-31" in asked["evidence"]
    assert asked["sql_allowed"] is True
    # the answer first, with the period it used, then the deck link and both tools
    assert result.startswith(note) and "1,250.5 bbl" in result
    assert f"/api/chat/export?conversation_id={cid}&format=pptx&lang={lang}&turn=1" in result and link_text in result
    assert ("Data, Export" if lang == "en" else "Data, Exporteren") in result
    # the link gives a PowerPoint of that answer only, drawn by the deck engine from the answer's rows
    stored += [
        {"role": "assistant", "content": result, "sql_code": "SELECT 1", "sql_response": None},
        {"role": "assistant", "content": "", "sql_code": None, "sql_response": json.dumps([json.dumps(ANSWER_ROWS)])},
    ]
    f = client.get(
        f"/api/chat/export?conversation_id={cid}&format=pptx&lang={lang}&turn=1",
        headers={"x-auto-ontology-user-id": "u1"},
    )
    assert f.status_code == 200 and f.headers["content-type"].startswith(export.MEDIA["pptx"])
    with zipfile.ZipFile(io.BytesIO(f.content)) as z:
        xml = " ".join(z.read(n).decode("utf-8", "ignore") for n in z.namelist() if n.endswith(".xml"))
    assert "1,250.5 bbl" in xml and "<a:tbl>" in xml and "/api/chat/export" not in xml
    assert ("25–31 Oct 2026" if lang == "en" else "25–31 okt 2026") in xml


def test_conversation_export_still_works(monkeypatch: pytest.MonkeyPatch) -> None:
    client, chat_router = _client(monkeypatch)
    _agent_path(monkeypatch, chat_router, AZIRRA)
    monkeypatch.setattr(export, "summary", lambda cid, uid: (1, 0))
    monkeypatch.setattr(chat_router, "get_pool", lambda: (_ for _ in ()).throw(AssertionError("agent started")))
    cid = str(uuid.uuid4())
    r = client.post("/api/chat/completions", headers={"x-auto-ontology-user-id": "u1"},
                    json={"question": "maak er een powerpoint van", "conversation_id": cid})  # fmt: skip
    assert f"/api/chat/export?conversation_id={cid}&format=pptx&lang=nl" in _frames(r.text)[0]["answer"]["response"]


def test_a_period_after_the_data_is_answered_without_a_query(monkeypatch: pytest.MonkeyPatch) -> None:
    client, chat_router = _client(monkeypatch)
    _agent_path(monkeypatch, chat_router, AZIRRA)
    monkeypatch.setattr(chat_router, "get_pool", lambda: (_ for _ in ()).throw(AssertionError("agent started")))
    r = client.post("/api/chat/completions", headers={"x-auto-ontology-user-id": "u1"},
                    json={"question": "show oil production in November 2026", "conversation_id": str(uuid.uuid4()),
                          "tools": ["data"]})  # fmt: skip
    text = _frames(r.text)[0]["answer"]["response"]
    assert "The data runs to *31 Oct 2026*" in text and "1–31 Oct 2026" in text


# --------------------------------------------------------------------------- (d) Export switched off


@pytest.mark.parametrize("how", ["composer", "admin"])
def test_deck_with_export_switched_off_is_refused(monkeypatch: pytest.MonkeyPatch, how: str) -> None:
    client, chat_router = _client(monkeypatch)
    _agent_path(monkeypatch, chat_router, AZIRRA)
    from auto_ontology.server.chat import tools

    monkeypatch.setattr(chat_router, "get_pool", lambda: (_ for _ in ()).throw(AssertionError("agent started")))
    body: dict[str, Any] = {"question": "create a deck for me on last weeks numbers", "conversation_id": str(uuid.uuid4())}
    if how == "composer":
        body["tools"] = ["data"]
    else:
        monkeypatch.setattr(tools, "powerpoint_allowed", lambda uid: False)
    r = client.post("/api/chat/completions", headers={"x-auto-ontology-user-id": "u1"}, json=body)
    text = _frames(r.text)[0]["answer"]["response"]
    assert text.startswith("I cannot make the deck:")
    assert ("Choose Export, or Auto, in Tools" if how == "composer" else "Admin → Tools") in text
    assert "/api/chat/export" not in text
