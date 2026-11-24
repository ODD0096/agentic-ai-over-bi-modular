"""Session fixture: one complete tiny-profile pipeline in a throw-away NEG-DEMO runtime."""

from __future__ import annotations

from pathlib import Path
from typing import Any

import pytest

from data_demo.nerava import settings
from data_demo.nerava.pipeline import canonical, extract
from data_demo.nerava.pipeline.validate import validate
from data_demo.nerava.sources.publish import publish
from data_demo.nerava.world.build import World


@pytest.fixture(scope="session")
def params(tmp_path_factory: pytest.TempPathFactory) -> settings.Params:
    return settings.make_params("tiny", runtime=tmp_path_factory.mktemp("neg_runtime"))


@pytest.fixture(scope="session")
def world(params: settings.Params) -> World:
    return World(params)


@pytest.fixture(scope="session")
def pipeline(params: settings.Params, world: World) -> dict[str, Any]:
    out: dict[str, Any] = {}
    out["base"] = publish(params, "base", world=world)
    out["ingest_base"] = extract.ingest(params)
    out["incremental"] = publish(params, "incremental", world=world)
    out["ingest_incremental"] = extract.ingest(params)
    out["build"] = canonical.build(params)
    out["report"] = validate(params, params.root / "reports" / "validation.json")
    return out


@pytest.fixture()
def con(params: settings.Params, pipeline: dict[str, Any]):  # noqa: ANN201
    c = canonical.connect(params)
    yield c
    c.close()


def q(c: Any, sql: str, *args: Any) -> list[tuple[Any, ...]]:
    return c.execute(sql, list(args)).fetchall()


ROOT = Path(__file__).resolve().parents[1]
