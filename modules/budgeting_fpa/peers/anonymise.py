"""Real SEC peers are shown under a letter, never under their name (owner decision, 12 Nov 2026).

The fixtures in ``fixtures/sec_real`` keep the issuer, ticker, CIK and companyfacts URL as SEC returned them: that is
the provenance a reviewer needs and the key from letter to company (the table in ``README.md``). Everything the
organisation's store and the screens get carries the letter instead: ``Peer A``, ``Peer B`` … in the basket order of
``manifest.json``, per basket. The ticker, CIK and source URL are withheld; the filing accession numbers and XBRL tags
stay on the facts, so every figure still traces to its filing.
"""

from __future__ import annotations

import json
import re
import string
from functools import lru_cache
from pathlib import Path
from typing import Any

MANIFEST = Path(__file__).resolve().parent / "fixtures" / "sec_real" / "manifest.json"

# words of an issuer's name that say nothing about which company it is
_GENERIC = {
    "inc", "corp", "corporation", "company", "co", "group", "holdings", "international", "worldwide", "system",
    "systems", "resources", "energy", "petroleum", "logistics", "de", "ltd", "llc", "plc",
}
_LINKS = {"of", "the", "and"}


def company_id(cik: str) -> str:
    return f"sec-cik-{cik}"


@lru_cache(maxsize=1)
def _members() -> tuple[tuple[str, str, str, str], ...]:
    """(company_id, letter alias, issuer name, ticker) of every real peer, in basket order."""
    m = json.loads(MANIFEST.read_text())
    out = []
    for b in m.get("baskets") or []:
        for i, x in enumerate(b.get("members") or []):
            out.append((company_id(x["cik"]), f"Peer {string.ascii_uppercase[i]}", x.get("issuer_name") or "",
                        x.get("ticker") or ""))
    return tuple(out)


def alias(cid: str) -> str | None:
    """The letter a real peer is shown under, or None (not a real peer)."""
    return next((a for c, a, _, _ in _members() if c == cid), None)


def _patterns(cid: str) -> list[re.Pattern[str]]:
    _, _, issuer, ticker = next(m for m in _members() if m[0] == cid)
    all_words = [w for w in re.split(r"[^A-Za-z]+", issuer) if w]
    words = {w for w in all_words if len(w) > 2 and w.lower() not in _GENERIC | _LINKS}
    # the whole name first ("Hub Group, Inc."), then each telling word with any initials before it ("C.H. Robinson")
    pats = [re.compile(r"\b" + r"\W+".join(map(re.escape, all_words)) + r"\b\.?", re.I)]
    pats += [re.compile(rf"(?:\b[A-Z]\.\s?){{0,3}}\b\w*{re.escape(w)}\w*\b(?:\W+(?:{'|'.join(_GENERIC)})\b)*",
                        re.I) for w in sorted(words, key=len, reverse=True)]
    if len(ticker) >= 3:
        pats.append(re.compile(rf"\b\w*{re.escape(ticker)}\w*\b", re.I))
    return pats


def scrub(text: str | None) -> str | None:
    """A text with every real peer's name and ticker replaced by its letter."""
    if not text:
        return text
    for cid, a, _, _ in _members():
        for p in _patterns(cid):
            text = p.sub(a, text)
    return text


def company(c: dict[str, Any]) -> dict[str, Any]:
    """A fixture's ``company`` block as the store and the screens may hold it."""
    a = alias(c.get("company_id") or "")
    if a is None:
        return c
    return {**c, "issuer_name": a, "name": a, "ticker": None, "ticker_map_title": None, "cik": None,
            "cik_check": None, "review_notes": [scrub(n) for n in c.get("review_notes") or []]}


def source(s: dict[str, Any] | None) -> dict[str, Any]:
    """A source block without the companyfacts URL (it names the company's CIK)."""
    return {k: v for k, v in (s or {}).items() if k != "document_url"}


def names() -> list[str]:
    """Every real peer's issuer name and ticker: what no response may contain (tests)."""
    return [x for _, _, issuer, ticker in _members() for x in (issuer, ticker) if x]
