"""A gate's module hook runs even in a worker process that has not imported the module's provider yet."""

from __future__ import annotations

from auto_ontology.server.work import gate_review, gates


def test_passed_loads_providers_before_the_module_hook(monkeypatch) -> None:
    calls: list[tuple] = []
    monkeypatch.setattr(gate_review, "ON_PASSED", {})

    def load() -> None:  # the provider import registers its hook, as fpa.controls does
        gate_review.ON_PASSED["mod_x"] = lambda cur, t, p, g, r, d: calls.append((t, p["id"], g, r, d))

    monkeypatch.setattr(gates, "load_providers", load)
    gate_review._passed(None, "t1", {"id": "pc-1", "module_id": "mod_x"}, "G1", "rv-1", "u1")
    assert calls == [("t1", "pc-1", "G1", "rv-1", "u1")]
