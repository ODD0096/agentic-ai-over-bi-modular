"""FF-PF-16 (PF-P2-02): a model file is checked against its recorded SHA-256 before it is unpickled."""

from __future__ import annotations

import pickle
from pathlib import Path
from typing import Any

import pytest

from auto_ontology.server.predict import engines, forecasts


class Boom:
    """Unpickling this would run code: the test proves a tampered file never gets that far."""

    def __reduce__(self) -> tuple[Any, ...]:
        return (pytest.fail, ("a tampered model file was unpickled",))


def test_save_returns_the_hash_and_load_checks_it(tmp_path: Path) -> None:
    p = str(tmp_path / "m.pkl")
    sha = engines.save({"form": "ets"}, p)
    assert engines.load(p, sha) == {"form": "ets"}


def test_a_tampered_file_is_refused_before_unpickling(tmp_path: Path) -> None:
    p = tmp_path / "m.pkl"
    sha = engines.save({"form": "ets"}, str(p))
    p.write_bytes(pickle.dumps(Boom()))
    with pytest.raises(engines.ArtifactIntegrityError):
        engines.load(str(p), sha)


def test_a_version_without_a_hash_records_it_once(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    p = str(tmp_path / "m.pkl")
    sha = engines.save([1, 2], p)
    calls: list[Any] = []
    monkeypatch.setattr(forecasts.store, "q", lambda sql, args, one=False: calls.append(args) or {"id": 7})
    monkeypatch.setattr(forecasts.store, "audit", lambda *a: calls.append(a[2]))
    assert forecasts.version_model("t", {"id": 7, "artifact_path": p, "artifact_sha256": None}) == [1, 2]
    assert calls == [(sha, 7), "model_artifact_hash_recorded"]


def test_a_version_with_a_wrong_hash_is_refused_and_audited(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    p = str(tmp_path / "m.pkl")
    engines.save([1, 2], p)
    seen: list[str] = []
    monkeypatch.setattr(forecasts.store, "audit", lambda *a: seen.append(a[2]))
    with pytest.raises(engines.ArtifactIntegrityError):
        forecasts.version_model("t", {"id": 7, "artifact_path": p, "artifact_sha256": "0" * 64})
    assert seen == ["model_artifact_refused"]
