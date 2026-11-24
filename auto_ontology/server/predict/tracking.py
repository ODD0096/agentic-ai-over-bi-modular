"""MLflow for Predictive Intelligence: experiments, runs, the model registry and monitoring, one workspace per organisation.

The tracking server (`MLFLOW_TRACKING_URI`, the docker compose service `mlflow`) keeps every training run with its
parameters, metrics, evidence, dataset and model file; the registry holds one registered model per prediction, with a
version for every model that was authorised for production and the alias `production` on the one in use; each
monitoring check is a metric on the production run. Without a server (unit tests, a laptop without docker) it falls
back to a SQLite store in the predictive data volume, without workspaces.

MLflow records; it never decides. Approvals, deployments and rollbacks happen in Frontier Finance (`governance.py`,
behind a named person and a reason) and are mirrored here afterwards. People see what MLflow holds in Frontier
Finance's own screens (Governance & Monitoring → Runs & registry); MLflow has no screen of its own in the product.
"""

from __future__ import annotations

import logging
import os
import re
import threading
import time
from contextlib import contextmanager
from pathlib import Path
from typing import Any, Iterator

import httpx

from . import store

logger = logging.getLogger(__name__)

PRODUCTION = "production"
_ready: set[str] = set()
_synced: dict[str, float] = {}
_lock = threading.Lock()


def server() -> str | None:
    """The tracking server's base URL (with its `/mlflow` prefix), or None for the local SQLite fallback."""
    return (os.environ.get("MLFLOW_TRACKING_URI") or "").rstrip("/") or None


def workspace(tenant_id: str) -> str:
    """An organisation's MLflow workspace: its tenant id in MLflow's alphabet (lowercase letters, digits, hyphens)."""
    return re.sub(r"-+", "-", re.sub(r"[^a-z0-9-]", "-", tenant_id.lower())).strip("-")[:63] or "org"


def _local_uri() -> str:
    from .pipeline import MLRUNS

    root = MLRUNS.parent
    root.mkdir(parents=True, exist_ok=True)
    return f"sqlite:///{root / 'mlflow.db'}"


def _ensure_workspace(ws: str) -> None:
    if ws in _ready:
        return
    base = server()
    r = httpx.get(f"{base}/api/3.0/mlflow/workspaces/{ws}", timeout=10)
    if r.status_code == 404 or (r.status_code >= 400 and "RESOURCE_DOES_NOT_EXIST" in r.text):
        r = httpx.post(f"{base}/api/3.0/mlflow/workspaces", json={"name": ws, "description": f"Frontier Finance · {ws}"}, timeout=10)
        if r.status_code >= 400 and "RESOURCE_ALREADY_EXISTS" not in r.text:
            r.raise_for_status()
    else:
        r.raise_for_status()
    _ready.add(ws)


@contextmanager
def scope(tenant_id: str) -> Iterator[Any]:
    """An MlflowClient bound to this organisation's workspace for the duration of the block."""
    os.environ.setdefault("GIT_PYTHON_REFRESH", "quiet")
    from mlflow.tracking import MlflowClient

    base = server()
    if not base:
        yield MlflowClient(tracking_uri=_local_uri(), registry_uri=_local_uri())
        return
    from mlflow.utils.workspace_context import WorkspaceContext

    ws = workspace(tenant_id)
    _ensure_workspace(ws)
    with WorkspaceContext(ws):
        yield MlflowClient(tracking_uri=base, registry_uri=base)


def experiment_name(tenant_id: str, spec: dict[str, Any]) -> str:
    """One MLflow experiment per prediction. In a workspace the name needs no organisation prefix."""
    name = f"spec-{spec['id']}-{spec['name']}"
    return (name if server() else f"{tenant_id}/{name}")[:250]


def spec_of(name: str) -> int | None:
    m = re.search(r"(?:^|/)spec-(\d+)-", name or "")
    return int(m.group(1)) if m else None


def _experiment(c: Any, tenant_id: str, spec: dict[str, Any]) -> str:
    name = experiment_name(tenant_id, spec)
    e = c.get_experiment_by_name(name)
    if e:
        return e.experiment_id
    kw = {} if server() else {"artifact_location": f"file://{Path(_local_uri()[10:]).parent / 'mlartifacts' / tenant_id}"}
    eid = c.create_experiment(name, tags={"frontier.spec_id": str(spec["id"]), "frontier.organisation": tenant_id}, **kw)
    return eid


# ----------------------------------------------------------------------------------------------- training runs


def log_training_run(tenant_id: str, spec: dict[str, Any], exp_id: int, *, run_name: str, engine: str, baseline: bool,
                     data_version: str, params: dict[str, Any], backtest: dict[str, Any], evidence: dict[str, Any],
                     dataset_path: str | None, model_path: str | None = None, model_version_id: int | None = None,
                     created_by: str | None = None) -> tuple[str | None, str | None]:
    """One training run (a model version of an experiment). Returns (mlflow experiment name, run id); (None, None)
    when MLflow cannot be reached — lineage stays in our own store either way."""
    try:
        with scope(tenant_id) as c:
            eid = _experiment(c, tenant_id, spec)
            tags = {"frontier.organisation": tenant_id, "frontier.spec_id": str(spec["id"]), "frontier.experiment_id": str(exp_id),
                    "engine": engine, "baseline": str(bool(baseline)).lower(), "data_version": str(data_version)}
            if model_version_id:
                tags["frontier.model_version_id"] = str(model_version_id)
            if created_by:
                tags["mlflow.user"] = created_by
            run = c.create_run(eid, run_name=run_name, tags=tags)
            rid = run.info.run_id
            for k, v in params.items():
                c.log_param(rid, k, str(v)[:500])
            for part in ("rolling", "holdout"):
                for mk in ("wape", "mae", "bias", "coverage80", "coverage95"):
                    v = (backtest.get(part) or {}).get(mk)
                    if isinstance(v, (int, float)):
                        c.log_metric(rid, f"{part}_{mk}", float(v))
            c.log_dict(rid, {k: v for k, v in evidence.items() if k != "backtest_rows"}, "evidence.json")
            if dataset_path and Path(dataset_path).exists():
                c.log_artifact(rid, dataset_path, "dataset")
            if model_path and Path(model_path).exists():
                c.log_artifact(rid, model_path, "model")
            c.set_terminated(rid, "FINISHED")
            return experiment_name(tenant_id, spec), rid
    except Exception as exc:  # noqa: BLE001
        logger.warning("MLflow logging failed: %s", exc)
        return None, None


def attach_model(tenant_id: str, run_id: str | None, model_version_id: int, model_path: str) -> None:
    """After the version row exists: its id as a tag and its model file as an artifact of the run."""
    if not run_id:
        return
    try:
        with scope(tenant_id) as c:
            c.set_tag(run_id, "frontier.model_version_id", str(model_version_id))
            if Path(model_path).exists():
                c.log_artifact(run_id, model_path, "model")
    except Exception as exc:  # noqa: BLE001
        logger.warning("MLflow: could not attach the model file: %s", exc)


# ----------------------------------------------------------------------------------------------- registry


def _registered_name(spec: dict[str, Any], tenant_id: str) -> str:
    """The prediction's name; with its spec id added when another prediction of the organisation has the same name."""
    name = re.sub(r"[/\\]", "-", spec["name"])[:190]
    twins = store.q("SELECT count(*) AS n FROM pi_spec WHERE tenant_id=%s AND name=%s", (tenant_id, spec["name"]), one=True)
    return f"{name} · spec {spec['id']}" if twins and twins["n"] > 1 else name


def _version_for(c: Any, name: str, run_id: str) -> Any:
    for v in c.search_model_versions(f"name='{name}'"):
        if v.run_id == run_id:
            return v
    return None


def mirror_spec(tenant_id: str, spec_id: int) -> None:
    """Mirror a prediction's deployments into the registry: a version per model ever authorised for production (in
    order), the alias `production` on the active one, and the authorisation (who, when, why) as version tags."""
    spec = store.q("SELECT * FROM pi_spec WHERE id=%s AND tenant_id=%s", (spec_id, tenant_id), one=True)
    if not spec:
        return
    deps = store.q("""SELECT d.*, mv.mlflow_run_id, mv.version_label, mv.status AS mv_status FROM pi_deployment d
                      JOIN pi_model_version mv ON mv.id=d.model_version_id
                      WHERE d.spec_id=%s AND d.tenant_id=%s ORDER BY d.at""", (spec_id, tenant_id))
    if not deps:
        return
    with scope(tenant_id) as c:
        name = _registered_name(spec, tenant_id)
        try:
            c.get_registered_model(name)
        except Exception:  # noqa: BLE001
            c.create_registered_model(name, tags={"frontier.spec_id": str(spec_id), "frontier.organisation": tenant_id},
                                      description=(spec.get("config") or {}).get("target", {}).get("unit") and
                                      f"Prediction {spec['name']} ({spec['config']['target']['unit']}), governed in Frontier Finance."
                                      or f"Prediction {spec['name']}, governed in Frontier Finance.")
        active = None
        for d in deps:
            if not d["mlflow_run_id"]:
                continue
            v = _version_for(c, name, d["mlflow_run_id"])
            if not v:
                v = c.create_model_version(name, f"runs:/{d['mlflow_run_id']}/model", run_id=d["mlflow_run_id"],
                                           tags={"frontier.model_version_id": str(d["model_version_id"]),
                                                 "frontier.version_label": d["version_label"]})
            for k, val in {"frontier.status": d["mv_status"], "frontier.deployment": d["status"],
                           "frontier.authorised_by": d["authorized_by"], "frontier.authorised_at": str(d["at"]),
                           "frontier.reason": (d["reason"] or "")[:4000]}.items():
                c.set_model_version_tag(name, v.version, k, str(val))
            if d["status"] == "active":
                active = v
        if active:
            c.set_registered_model_alias(name, PRODUCTION, active.version)
        else:
            try:
                c.delete_registered_model_alias(name, PRODUCTION)
            except Exception:  # noqa: BLE001
                pass


def mirror_spec_safe(tenant_id: str, spec_id: int) -> None:
    try:
        mirror_spec(tenant_id, spec_id)
    except Exception as exc:  # noqa: BLE001 — the decision is recorded in our store; the mirror catches up on sync
        logger.warning("MLflow registry mirror failed: %s", exc)


# ----------------------------------------------------------------------------------------------- monitoring


def log_monitoring(tenant_id: str, rows: list[dict[str, Any]]) -> None:
    """Each monitoring check as a metric on the production run (`monitor_<check>`), its latest status as a tag."""
    try:
        runs = {r["id"]: r["mlflow_run_id"] for r in store.q(
            "SELECT id, mlflow_run_id FROM pi_model_version WHERE tenant_id=%s AND mlflow_run_id IS NOT NULL", (tenant_id,))}
        with scope(tenant_id) as c:
            for row in rows:
                rid = runs.get(row.get("model_version_id"))
                if not rid:
                    continue
                at = row.get("at")
                ts = int(at.timestamp() * 1000) if hasattr(at, "timestamp") else int(time.time() * 1000)
                if isinstance(row.get("value"), (int, float)):
                    c.log_metric(rid, f"monitor_{row['check_name']}", float(row["value"]), timestamp=ts)
                c.set_tag(rid, f"monitor.{row['check_name']}", row["status"])
    except Exception as exc:  # noqa: BLE001
        logger.warning("MLflow monitoring log failed: %s", exc)


# ----------------------------------------------------------------------------------------------- sync and status


def sync(tenant_id: str) -> dict[str, int]:
    """Bring this organisation's workspace up to date with our store: a run for every model version without one in
    the workspace (models trained before the tracking server existed), the registry, and the monitoring history."""
    from . import dataset

    made = registered = monitored = 0
    with _lock:
        with scope(tenant_id) as c:
            known: set[str] = set()
            for e in c.search_experiments():
                for r in c.search_runs([e.experiment_id], max_results=1000):
                    known.add(r.info.run_id)
        rows = store.q("""SELECT mv.*, e.started_by, s.name AS spec_name, s.config AS spec_config, ds.path AS dataset_path
                          FROM pi_model_version mv JOIN pi_experiment e ON e.id=mv.experiment_id JOIN pi_spec s ON s.id=mv.spec_id
                          LEFT JOIN pi_dataset ds ON ds.id=e.dataset_id
                          WHERE mv.tenant_id=%s ORDER BY mv.id""", (tenant_id,))
        for mv in rows:
            if mv["mlflow_run_id"] and mv["mlflow_run_id"] in known:
                continue
            spec = {"id": mv["spec_id"], "name": mv["spec_name"], "config": mv["spec_config"]}
            model_path = str(dataset.DATA_ROOT / tenant_id / "models" / f"model-{mv['id']}.pkl")
            mexp, rid = log_training_run(
                tenant_id, spec, mv["experiment_id"], run_name=f"{mv['version_label']} · {mv['engine']}", engine=mv["engine"],
                baseline=mv["is_baseline"], data_version=(mv["evidence"] or {}).get("data_version", ""),
                params={"engine": mv["engine"], **{k: v for k, v in (mv["params"] or {}).items() if v is not None}},
                backtest=mv["metrics"] or {}, evidence=mv["evidence"] or {}, dataset_path=mv["dataset_path"],
                model_path=model_path, model_version_id=mv["id"], created_by=mv["created_by"])
            if rid:
                store.q("UPDATE pi_model_version SET mlflow_run_id=%s WHERE id=%s", (rid, mv["id"]))
                store.q("UPDATE pi_experiment SET mlflow_experiment=%s WHERE id=%s", (mexp, mv["experiment_id"]))
                made += 1
        for s in store.q("SELECT DISTINCT spec_id FROM pi_deployment WHERE tenant_id=%s", (tenant_id,)):
            mirror_spec(tenant_id, s["spec_id"])
            registered += 1
        mon = store.q("SELECT * FROM pi_monitoring WHERE tenant_id=%s AND model_version_id IS NOT NULL ORDER BY at", (tenant_id,))
        if made and mon:
            log_monitoring(tenant_id, mon)
            monitored = len(mon)
        _synced[tenant_id] = time.time()
    return {"runs_logged": made, "predictions_registered": registered, "monitoring_points": monitored}


def ensure_synced(tenant_id: str) -> None:
    if tenant_id not in _synced and server():
        try:
            sync(tenant_id)
        except Exception as exc:  # noqa: BLE001
            logger.warning("MLflow sync failed: %s", exc)


def status(tenant_id: str) -> dict[str, Any]:
    """What this organisation's workspace holds: its experiments, runs and registered models."""
    base = server()
    if not base:
        return {"available": False, "note": "No MLflow tracking server is configured; runs are kept in a local store."}
    ensure_synced(tenant_id)
    ws = workspace(tenant_id)

    with scope(tenant_id) as c:
        exps = [e for e in c.search_experiments() if spec_of(e.name)]
        live = {r["id"] for r in store.q("SELECT id FROM pi_spec WHERE tenant_id=%s", (tenant_id,))}
        n_runs = 0
        runs_by_mv: dict[str, dict[str, str]] = {}
        for e in exps:
            for r in c.search_runs([e.experiment_id], max_results=1000):
                n_runs += 1
                mv = r.data.tags.get("frontier.model_version_id")
                if mv:
                    runs_by_mv[mv] = {"run_id": r.info.run_id, "experiment_id": e.experiment_id}
        models = []
        for m in c.search_registered_models():
            versions = sorted(c.search_model_versions(f"name='{m.name}'"), key=lambda v: int(v.version))
            aliases = {v: k for k, v in (m.aliases or {}).items()} if isinstance(m.aliases, dict) else {}
            models.append({
                "name": m.name,
                "spec_id": int(m.tags.get("frontier.spec_id")) if (m.tags or {}).get("frontier.spec_id") else None,
                "production_version": (m.aliases or {}).get(PRODUCTION) if isinstance(m.aliases, dict) else None,
                "versions": [{"version": v.version, "run_id": v.run_id, "alias": aliases.get(v.version),
                              "model_version_id": (v.tags or {}).get("frontier.model_version_id"),
                              "label": (v.tags or {}).get("frontier.version_label"),
                              "deployment": (v.tags or {}).get("frontier.deployment"),
                              "authorised_by": (v.tags or {}).get("frontier.authorised_by"),
                              "authorised_at": (v.tags or {}).get("frontier.authorised_at")} for v in versions],
            })
    return {"available": True, "workspace": ws,
            "experiments": [{"id": e.experiment_id, "name": e.name, "spec_id": spec_of(e.name), "live": spec_of(e.name) in live} for e in exps],
            "runs": n_runs, "runs_by_model_version": runs_by_mv, "registered_models": models,
            "last_sync": _synced.get(tenant_id)}
