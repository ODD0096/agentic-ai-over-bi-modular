"""The Scenario Simulation façade switch (spec 01 §13.2 step 3/9: built behind a flag, with a rollback switch).

On by default. ``FF_SIMULATION_V1=0`` turns the façade off: ``/api/simulation/v1`` answers a typed 503
``NOT_ENABLED``, the simulation widget providers return NOT_READY. Nothing is deleted and the legacy ``/api/fpa``
scenario services keep working (they are the compatibility path).
"""

from __future__ import annotations

import os

FLAG = "FF_SIMULATION_V1"


def enabled() -> bool:
    return os.environ.get(FLAG, "1").strip().lower() not in ("0", "false", "off", "no")


def state() -> dict[str, object]:
    on = enabled()
    return {
        "simulation_v1": on,
        "flag": FLAG,
        "status": "ENABLED" if on else "ROLLED_BACK",
        "kept_when_off": [
            "/api/fpa/scenarios services",
            "fpa_scenario and run history",
            "engines",
        ],
    }
