"""Chat exports: asking for a PDF, Word or PowerPoint export gives a download link, and the file holds the answers."""

from __future__ import annotations

import io
import json
import uuid
import zipfile

import pytest

from auto_ontology.server.chat import export


@pytest.mark.parametrize(
    "message, fmt",
    [
        ("export this as pdf", "pdf"),
        ("Can you export the answer to PDF?", "pdf"),
        ("download it as a word document", "docx"),
        ("exporteer dit naar word", "docx"),
        ("geef me dit als pdf", "pdf"),
        ("maak er een powerpoint van", "pptx"),
        ("export to ppt please", "pptx"),
        ("save this as slides", "pptx"),
        ("kun je dit als PowerPoint presentatie exporteren", "pptx"),
        ("in word graag", "docx"),
    ],
)
def test_export_requests_are_recognised(message: str, fmt: str) -> None:
    assert export.export_format(message) == fmt


@pytest.mark.parametrize(
    "message",
    [
        "how many loans per stage",
        "what does the PDF policy say about provisions",  # a question about a document, not an export
        "which word describes stage 2 best",
        "export this",  # no format named: ask the normal way
        "export this as pdf or word",  # two formats: not guessed
        "",
    ],
)
def test_other_messages_are_not_exports(message: str) -> None:
    assert export.export_format(message) is None


MESSAGES = [
    {
        "role": "user",
        "content": "total ECL per stage",
        "sql_code": None,
        "sql_response": None,
    },
    {
        "role": "assistant",
        "content": "ECL is *182.3M* in total.",
        "sql_code": "select 1",
        "sql_response": None,
    },
    {
        "role": "assistant",
        "content": "",
        "sql_code": None,
        "sql_response": json.dumps(
            [json.dumps([{"stage": 1, "ecl": 10.5}, {"stage": 2, "ecl": 20}])]
        ),
    },
    {
        "role": "user",
        "content": "export this as pdf",
        "sql_code": None,
        "sql_response": None,
    },
    {
        "role": "assistant",
        "content": "Your PDF export ... *</api/chat/export?conversation_id=x&format=pdf|Download>*",
        "sql_code": None,
        "sql_response": None,
    },
    {
        "role": "user",
        "content": "and per product?",
        "sql_code": None,
        "sql_response": None,
    },
    {
        "role": "assistant",
        "content": "```chart\n"
        + json.dumps(
            {
                "type": "hbar",
                "title": "ECL by product",
                "x": {"key": "product"},
                "series": [{"key": "ecl_usd"}],
                "data": [
                    {"product": "Cards", "ecl_usd": 1234567.5},
                    {"product": "Mortgage", "ecl_usd": 7654321.0},
                ],
            }
        )
        + "\n```",
        "sql_code": None,
        "sql_response": None,
    },
    {
        "role": "assistant",
        "content": "By product: see the chart.",
        "sql_code": None,
        "sql_response": None,
    },
]


def test_turns_keep_answers_and_tables_and_skip_export_requests() -> None:
    t = export.turns(MESSAGES)
    assert [x["question"] for x in t] == ["total ECL per stage", "and per product?"]
    assert t[0]["rows"] == [{"stage": 1, "ecl": 10.5}, {"stage": 2, "ecl": 20}]
    assert [c["title"] for c in t[1]["charts"]] == ["ECL by product"] and t[1][
        "answer"
    ] == "By product: see the chart."
    blocks = export.blocks("ECL review", t, "en", "pdf", "2026-11-09")
    tables = [v for k, v in blocks if k == "table"]
    assert ("p", "ECL is 182.3M in total.") in blocks
    assert tables[0].columns == ["Stage", "Ecl"] and tables[0].rows == [
        [1, 10.5],
        [2, 20],
    ]


@pytest.mark.parametrize("fmt", ["pdf", "docx", "pptx"])
def test_files_are_valid_and_hold_the_answers(
    monkeypatch: pytest.MonkeyPatch, fmt: str
) -> None:
    monkeypatch.setattr(export, "load", lambda cid, uid: ("ECL review", MESSAGES))
    data, name = export.build(uuid.uuid4(), "u1", fmt)
    assert name == f"ECL_review.{fmt}"
    if fmt == "pdf":
        assert data.startswith(b"%PDF-1.4") and b"182.3M" in data
        # both tables with every row, the chart note, and a page footer
        for cell in (
            b"10.50",
            b"20",
            b"Cards",
            b"1,234,567.50",
            b"7,654,321",
            b"ECL by product",
            b"1 / 1",
        ):
            assert cell in data, cell
        return
    with zipfile.ZipFile(io.BytesIO(data)) as z:
        text = " ".join(
            z.read(n).decode("utf-8", "ignore")
            for n in z.namelist()
            if n.endswith(".xml")
        )
    assert "182.3M" in text and "total ECL per stage" in text
    assert "Mortgage" in text and "10.50" in text
    if fmt == "docx":
        assert "1,234,567.50" in text and text.count("<w:tbl>") == 2
    else:
        # drawn by the app's deck engine: 16:9 storyline frame, a native chart and native tables
        names = zipfile.ZipFile(io.BytesIO(data)).namelist()
        assert any(n.startswith("ppt/charts/") for n in names)
        assert "$1.2M" in text and "<a:tbl>" in text
        from pptx import Presentation

        deck = Presentation(io.BytesIO(data))
        assert deck.slide_width / deck.slide_height > 1.7  # 16:9


def test_long_titles_are_never_cut(monkeypatch: pytest.MonkeyPatch) -> None:
    long_q = (
        "Hoe heeft de toegewezen omzet zich per maand ontwikkeld over het hele jaar, en welke maanden "
        * 2
    )
    msgs = [
        {
            "role": "user",
            "content": long_q.strip(),
            "sql_code": None,
            "sql_response": None,
        },
        {
            "role": "assistant",
            "content": "Zie de tabel.",
            "sql_code": None,
            "sql_response": None,
        },
    ]
    monkeypatch.setattr(export, "load", lambda cid, uid: (long_q[:50], msgs))
    for fmt in ("pptx", "docx"):
        data, _ = export.build(uuid.uuid4(), "u1", fmt, "nl")
        with zipfile.ZipFile(io.BytesIO(data)) as z:
            text = " ".join(
                z.read(n).decode("utf-8", "ignore")
                for n in z.namelist()
                if n.endswith(".xml")
            )
        assert long_q.strip() in text, fmt
    from auto_ontology.server.packs.deck import title_size

    assert title_size("short", 25, 85) == 25 and 15 <= title_size(long_q, 25, 85) < 25


def test_nothing_to_export(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(export, "load", lambda cid, uid: ("Empty", MESSAGES[3:5]))
    with pytest.raises(ValueError):
        export.build(uuid.uuid4(), "u1", "pdf")
    assert "ask your question first" in export.reply(uuid.uuid4(), "pdf", (0, 0))


def test_reply_says_what_the_file_holds_in_the_users_language() -> None:
    cid = uuid.uuid4()
    en = export.reply(cid, "pdf", (2, 3), export.language("export this as pdf"))
    assert "2 questions" in en and "3 result tables" in en and "&lang=en" in en
    nl = export.reply(
        cid, "pdf", (1, 1), export.language("Exporteer dit gesprek als PDF")
    )
    assert nl.startswith("Je PDF-export") and "1 vraag" in nl and "&lang=nl" in nl
    assert (
        export.language("in word graag") == "nl"
        and export.language("save this as slides") == "en"
    )


def test_dutch_file_labels(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(export, "load", lambda cid, uid: ("ECL review", MESSAGES))
    data, _ = export.build(uuid.uuid4(), "u1", "pdf", "nl")
    assert b"Grafiek: ECL by product" in data and b"Resultaat" in data


def test_long_tables_are_capped_and_say_so() -> None:
    rows = [{"n": i} for i in range(export.MAX_ROWS + 5)]
    t = export._table(rows, "Result")
    assert len(t.rows) == export.MAX_ROWS and t.total_rows == export.MAX_ROWS + 5
    from auto_ontology.server.chat.export_render import to_pdf

    pdf = to_pdf([("table", t)], "f")
    assert f"First {export.MAX_ROWS:,} of {export.MAX_ROWS + 5:,} rows".encode() in pdf


def _client(monkeypatch: pytest.MonkeyPatch):  # noqa: ANN202
    monkeypatch.setattr(
        "auto_ontology.utils.llm_invoke.get_llm_client", lambda *a, **k: None
    )
    monkeypatch.setattr(
        "auto_ontology.utils.llm_invoke.get_non_reasoning_llm_client",
        lambda *a, **k: None,
    )
    from fastapi import FastAPI
    from fastapi.testclient import TestClient

    from auto_ontology.server.chat import router as chat_router

    app = FastAPI()
    app.include_router(chat_router.router, prefix="/api")
    return TestClient(app), chat_router


def test_chat_answers_an_export_request_with_a_link_and_no_agent(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    client, chat_router = _client(monkeypatch)
    from types import SimpleNamespace

    saved: list[dict] = []
    monkeypatch.setattr(
        chat_router,
        "prepare_conversation",
        lambda **kw: SimpleNamespace(history=[], analytics_id="a1"),
    )
    monkeypatch.setattr(
        chat_router, "persist_assistant_result", lambda **kw: saved.append(kw)
    )
    monkeypatch.setattr(export, "summary", lambda cid, uid: (1, 1))
    monkeypatch.setattr(
        chat_router,
        "get_pool",
        lambda: (_ for _ in ()).throw(AssertionError("agent started")),
    )
    cid = str(uuid.uuid4())
    r = client.post(
        "/api/chat/completions",
        headers={"x-auto-ontology-user-id": "u1"},
        json={"question": "export this as a word document", "conversation_id": cid},
    )
    assert r.status_code == 200
    frames = [
        json.loads(line[6:])
        for line in r.text.splitlines()
        if line.startswith("data: {")
    ]
    assert frames[0]["type"] == "result"
    assert (
        f"/api/chat/export?conversation_id={cid}&format=docx&lang=en"
        in frames[0]["answer"]["response"]
    )
    assert saved and saved[0]["sql_code"] is None


def test_export_route_returns_the_file_for_its_owner(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    client, _ = _client(monkeypatch)
    from auto_ontology.server.chat.conversation_dal import ConversationAccessError

    def load(cid, uid):  # noqa: ANN001, ANN202
        if uid != "owner":
            raise ConversationAccessError(str(cid))
        return "ECL review", MESSAGES

    monkeypatch.setattr(export, "load", load)
    cid = str(uuid.uuid4())
    ok = client.get(
        f"/api/chat/export?conversation_id={cid}&format=pptx",
        headers={"x-auto-ontology-user-id": "owner"},
    )
    assert ok.status_code == 200 and ok.headers["content-type"].startswith(
        export.MEDIA["pptx"]
    )
    assert 'filename="ECL_review.pptx"' in ok.headers["content-disposition"]
    other = client.get(
        f"/api/chat/export?conversation_id={cid}&format=pptx",
        headers={"x-auto-ontology-user-id": "x"},
    )
    assert other.status_code == 404
    bad = client.get(
        f"/api/chat/export?conversation_id={cid}&format=exe",
        headers={"x-auto-ontology-user-id": "owner"},
    )
    assert bad.status_code == 422


def test_chat_answers_a_document_question_with_passages_and_no_agent(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    client, chat_router = _client(monkeypatch)
    from types import SimpleNamespace

    saved: list[dict] = []
    monkeypatch.setattr(
        chat_router,
        "prepare_conversation",
        lambda **kw: SimpleNamespace(history=[], analytics_id="a1"),
    )
    monkeypatch.setattr(
        chat_router, "persist_assistant_result", lambda **kw: saved.append(kw)
    )
    monkeypatch.setattr(
        chat_router.chat_documents,
        "document_answer",
        lambda uid, q, cid: "From your organisation's documents: …"
        if uid == "u1"
        else None,
    )
    monkeypatch.setattr(
        chat_router,
        "get_pool",
        lambda: (_ for _ in ()).throw(AssertionError("agent started")),
    )
    r = client.post(
        "/api/chat/completions",
        headers={"x-auto-ontology-user-id": "u1"},
        json={
            "question": "what does the diesel contract say",
            "conversation_id": str(uuid.uuid4()),
        },
    )
    frames = [
        json.loads(line[6:])
        for line in r.text.splitlines()
        if line.startswith("data: {")
    ]
    assert frames[0]["answer"]["response"].startswith(
        "From your organisation's documents"
    )
    assert saved and saved[0]["sql_code"] is None
