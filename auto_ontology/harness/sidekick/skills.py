"""Which skills an agent follows for one task, at which version (Harness V3.1 H3, FF-H3-03).

A skill is an instruction package from the library (``packs.library._builtin_skills``: a module's ``skills/*.md``, the
report and format skills): method, house style or rules — never a permission (it gives no tool). Before, a team agent
was given every skill of its module on every task (the FP&A agents the peer-benchmark method for a variance question).
Now:

* **Selection** — a skill with triggers is given only when the task names one of them; a skill without triggers (a
  module's general insight rules) is always given. The triggers are here, in code, versioned and tested with it.
* **Pinning** — each skill carries its version: the first twelve hex digits of the SHA-256 of its text. The run records
  ``name@version`` of every skill it was given, so an answer can be traced to the exact instructions it followed.

Nothing here changes what an organisation chose: the skills an administrator set for an agent (Admin → Agents) are the
candidates; selection only leaves out the ones this task does not need.
"""

from __future__ import annotations

import hashlib
import re
from dataclasses import dataclass
from typing import Any

# skill file stem → words in the task that make it required (none: always given)
TRIGGERS: dict[str, tuple[str, ...]] = {
    "benchmark_methodology": ("benchmark", "peer", "peers", "percentile", "competitor", "competitors", "industry",
                              "sector", "vergelijkbare", "branche"),
    "finance_verification": ("statement", "statements", "balance sheet", "cash flow", "reconcile", "reconciliation",
                             "tie out", "tie-out", "verify", "verification", "check", "control", "controls", "version",
                             "consolidation", "intercompany", "outlook", "latest estimate", "three-statement",
                             "balans", "kasstroom", "aansluiting", "controle", "versie"),
    "budgeting": ("budget", "budgets", "variance", "variances", "forecast", "plan", "target", "targets", "outlook",
                  "latest estimate", "commentary", "gap", "overspend", "underspend", "begroting", "afwijking",
                  "prognose", "doel", "toelichting"),
}


@dataclass(frozen=True)
class Skill:
    ref: str
    name: str
    version: str
    body: str
    triggers: tuple[str, ...]

    @property
    def pinned(self) -> str:
        return f"{self.name}@{self.version}"

    def view(self) -> dict[str, Any]:
        return {"ref": self.ref, "name": self.name, "version": self.version}


def _version(body: str) -> str:
    return hashlib.sha256(body.encode("utf-8")).hexdigest()[:12]


def catalogue() -> dict[str, Skill]:
    """Every built-in skill of the library by name, with its version and triggers (empty when the library cannot be
    read: then no skill is given, as before when the library failed)."""
    try:
        from auto_ontology.server.packs.library import _builtin_skills  # noqa: PLC0415

        lib = _builtin_skills()
    except Exception:  # noqa: BLE001
        return {}
    out: dict[str, Skill] = {}
    for ref, s in lib.items():
        body = str(s.get("body") or "")
        name = str(s["name"])
        out[name] = Skill(ref, name, _version(body), body, TRIGGERS.get(ref.rsplit(":", 1)[-1], ()))
    return out


def _norm(text: str) -> str:
    return re.sub(r"\s+", " ", text.casefold())


def required(skill: Skill, task: str) -> bool:
    """Whether *task* needs *skill*: always when it has no triggers, else when the task names one of them."""
    if not skill.triggers:
        return True
    t = _norm(task)
    return any(re.search(r"\b" + re.escape(w) + r"\b", t) for w in skill.triggers)


def select(names: list[str] | tuple[str, ...], task: str) -> list[Skill]:
    """The skills among *names* (an agent's candidates) that *task* needs, in their order, pinned."""
    cat = catalogue()
    return [cat[n] for n in names if n in cat and required(cat[n], task)]


def prompt(chosen: list[Skill]) -> str:
    """The skills as an agent is told to follow them (empty without skills)."""
    if not chosen:
        return ""
    return "Follow these skills:\n" + "\n".join(f"- {s.name} (version {s.version}): {s.body}" for s in chosen) + "\n\n"
