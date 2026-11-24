"""The AI library: built-in skills, format settings and how the PowerPoint tool applies them (no database needed)."""

import pytest
from fastapi import HTTPException

from auto_ontology.server.packs import deck as DK
from auto_ontology.server.packs import library


def test_builtin_skills_cover_report_styles_and_formats():
    b = library._builtin_skills()
    assert "builtin:report:board" in b and b["builtin:report:board"]["kind"] == "content"
    assert {k for k, v in b.items() if v["kind"] == "format"} >= {"builtin:format:storyline", "builtin:format:minimal"}
    assert all(set(v["tools"]) <= library.TOOL_IDS for v in b.values())


def test_every_tool_slot_has_a_builtin_skill_or_none():
    b = library._builtin_skills().values()
    for t in library.TOOLS:
        for slot in t["slots"]:
            assert any(s["kind"] == slot and t["id"] in s["tools"] for s in b), (t["id"], slot)


def test_format_settings_are_checked():
    ok = library._clean_settings("format", {"accent": "#112233", "heading_font": "Calibri"})
    assert ok["accent"] == "#112233" and ok["heading_font"] == "Calibri" and ok["decision_callouts"] is True
    with pytest.raises(HTTPException):
        library._clean_settings("format", {"accent": "red"})
    assert library._clean_settings("content", {"accent": "#112233"}) == {}


def test_the_source_line_is_not_a_format_setting():
    assert "show_sources" not in library.FORMAT_DEFAULTS


def test_deck_theme_applies_and_restores():
    before = (DK.VIOLET, DK.SERIF, DK.SANS, DK.DECISIONS)
    with DK.theme({"accent": "#1F2937", "heading_font": "Calibri", "body_font": "Calibri", "decision_callouts": False}):
        assert str(DK.VIOLET) == "1F2937" and DK.SERIF == "Calibri" and DK.DECISIONS is False and DK.SERIES[0] == DK.VIOLET
    assert (DK.VIOLET, DK.SERIF, DK.SANS, DK.DECISIONS) == before


def test_prompt_files_are_found_with_their_users():
    files = library._prompt_files()
    assert "platform/dashboard_suggestions" in files and "credit_risk/analysis" in files
    assert "Tile analysis" in library._used_by("credit_risk/analysis")
