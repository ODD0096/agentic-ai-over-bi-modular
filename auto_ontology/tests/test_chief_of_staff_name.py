"""The AI assistant is called the Chief of Staff wherever a person reads it (master outline §3.4/§9; owner, 13 Nov 2026).

"Sidekick" stays only as an alias in identifiers that audit trails and contracts already hold: the agent id
``ff.sidekick.coordinator``, the ``ff.sidekick.CoordinatorResult.v1`` contract, the ``sidekick_answered`` event and the
``Sidekick`` React component.
"""

import re
from pathlib import Path

from auto_ontology.server import agents_registry
from auto_ontology.server.chat import general

ROOT = Path(__file__).resolve().parents[2]
WORD = re.compile(r"\bSidekick\b")
# a quoted string or JSX text that holds the word: text a person reads, not an identifier or a comment
VISIBLE = re.compile(
    r"""(['"`])[^'"`\n]*\bSidekick\b[^'"`\n]*\1|>[^<>{}\n]*\bSidekick\b[^<>{}\n]*<"""
)


def test_the_chat_introduces_itself_as_the_chief_of_staff():
    for text in (general.SYSTEM, *general.FALLBACK.values()):
        assert "Chief of Staff" in text and not WORD.search(text)


def test_the_coordinator_is_named_chief_of_staff_and_keeps_its_id():
    (coordinator,) = [
        a for a in agents_registry.CATALOG if a.id == "ff.sidekick.coordinator"
    ]
    assert coordinator.name == "Chief of Staff"
    assert coordinator.output_schema == "ff.sidekick.CoordinatorResult.v1"


def test_the_shipped_prompts_do_not_say_sidekick():
    for f in (
        "auto_ontology/server/packs/prompts/ff_sidekick_coordinator.md",
        "auto_ontology/server/work/prompts/chat.md",
    ):
        body = (ROOT / f).read_text()
        assert "Chief of Staff" in body and not WORD.search(body), f


def test_no_frontend_text_says_sidekick():
    hits = [
        f"{p.relative_to(ROOT)}:{n}"
        for p in (ROOT / "frontend").rglob("*.ts*")
        if "node_modules" not in p.parts and ".next" not in p.parts
        for n, line in enumerate(p.read_text(errors="ignore").splitlines(), 1)
        if VISIBLE.search(line)
        and not line.lstrip().startswith(("import ", "//", "/*", "*"))
    ]
    assert hits == []
