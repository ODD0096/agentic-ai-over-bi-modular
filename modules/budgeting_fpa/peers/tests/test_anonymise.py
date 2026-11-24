"""Real SEC peers carry a letter, never their name, ticker, CIK or companyfacts URL (owner decision 12 Nov 2026)."""

from __future__ import annotations

import json
import re
from pathlib import Path

from modules.budgeting_fpa.peers import anonymise as PA

REAL = Path(__file__).resolve().parents[1] / "fixtures" / "sec_real"


def leaks(text: str) -> list[str]:
    """Every real peer's telling name word or ticker (three letters or more) found in ``text``."""
    found = []
    for x in PA.names():
        if re.fullmatch(r"[A-Z]{3,5}", x):
            if re.search(rf"\b{x}\b", text):
                found.append(x)
            continue
        for w in re.split(r"[^A-Za-z]+", x):
            if len(w) > 2 and w.lower() not in PA._GENERIC | PA._LINKS and re.search(rf"\b{w}\b", text, re.I):
                found.append(w)
    return found


def test_every_real_peer_has_a_letter_in_basket_order() -> None:
    m = json.loads((REAL / "manifest.json").read_text())
    for b in m["baskets"]:
        letters = [PA.alias(PA.company_id(x["cik"])) for x in b["members"]]
        assert letters == [f"Peer {c}" for c in "ABCDE"[: len(letters)]]
    assert PA.alias("syn-up-01") is None  # a synthetic company keeps its fictional name


def test_a_real_company_block_withholds_name_ticker_cik_and_url() -> None:
    for p in sorted(REAL.glob("*.json")):
        if p.name == "manifest.json":
            continue
        d = json.loads(p.read_text())
        c = PA.company(d["company"])
        assert c["name"] == c["issuer_name"] == PA.alias(d["company"]["company_id"])
        assert c["ticker"] is None and c["cik"] is None
        assert "document_url" not in PA.source(d["source"])
        assert not leaks(json.dumps(c) + json.dumps(PA.source(d["source"]))), p.name


def test_scrub_replaces_names_and_tickers_and_leaves_ordinary_words() -> None:
    text = "C.H. Robinson and Hub Group, Inc. against EOG; Occidental (OxyChem) and Ryder. Recall the group."
    out = PA.scrub(text)
    assert not leaks(out)
    assert "Recall the group." in out and "Peer B" in out and "Peer E" in out
    assert PA.scrub(None) is None and PA.scrub("") == ""


def test_the_fixture_review_notes_name_no_company() -> None:
    notes = [n for p in REAL.glob("*.json") if p.name != "manifest.json"
             for n in json.loads(p.read_text())["company"].get("review_notes") or []]
    assert notes and not leaks(" ".join(notes))
