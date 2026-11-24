"""The backend's line to Dagster (``orchestration/dagster``): reload its definitions after a pipeline is created, launch
a pipeline's job and read a run's state, over Dagster's GraphQL API. Nothing here runs a pipeline itself: when Dagster
is not reachable, the caller says so instead of running it another way."""

from __future__ import annotations

import os
from typing import Any

import httpx

URL = os.environ.get("DAGSTER_URL", "http://dagster-webserver:3070/dagster").rstrip("/")
# Dagster's UI as browsers reach it: through the app, which relays /dagster to platform administrators only
PUBLIC_URL = os.environ.get("DAGSTER_PUBLIC_URL", "/dagster").rstrip("/")
LOCATION = "data_operations"


class DagsterUnavailable(RuntimeError):
    pass


def _gql(
    query: str, variables: dict[str, Any] | None = None, timeout: float = 60
) -> dict[str, Any]:
    try:
        r = httpx.post(
            f"{URL}/graphql",
            json={"query": query, "variables": variables or {}},
            timeout=timeout,
        )
    except httpx.HTTPError as exc:
        raise DagsterUnavailable(f"Dagster is not reachable at {URL}: {exc}") from exc
    if r.status_code >= 400:
        raise DagsterUnavailable(f"Dagster answered {r.status_code}: {r.text[:200]}")
    body = r.json()
    if body.get("errors"):
        raise DagsterUnavailable(body["errors"][0].get("message", "Dagster error"))
    return body["data"]


def up() -> bool:
    try:
        _gql("{ version }", timeout=3)
        return True
    except DagsterUnavailable:
        return False


def reload() -> None:
    """Load the definitions again (a new pipeline becomes an asset, a job and maybe a schedule); raises when Dagster
    cannot load them, with its reason."""
    d = _gql(
        """mutation($l: String!) { reloadRepositoryLocation(repositoryLocationName: $l) {
                  __typename ... on PythonError { message }
                  ... on WorkspaceLocationEntry { name locationOrLoadError { __typename ... on PythonError { message } } }
             } }""",
        {"l": LOCATION},
        timeout=120,
    )
    res = d["reloadRepositoryLocation"]
    err = (
        res
        if res["__typename"] == "PythonError"
        else (res.get("locationOrLoadError") or {})
    )
    if err.get("__typename") == "PythonError":
        raise DagsterUnavailable(
            f"Dagster could not load the definitions: {err['message'][:300]}"
        )


def launch(job: str) -> str:
    """Launch a job; its Dagster run id."""
    d = _gql(
        """mutation($p: ExecutionParams!) { launchRun(executionParams: $p) {
                  __typename ... on LaunchRunSuccess { run { runId } } ... on PythonError { message }
                  ... on PipelineNotFoundError { message } ... on InvalidSubsetError { message }
                  ... on RunConfigValidationInvalid { errors { message } } } }""",
        {
            "p": {
                "selector": {
                    "repositoryLocationName": LOCATION,
                    "repositoryName": "__repository__",
                    "jobName": job,
                },
                "runConfigData": {},
            }
        },
    )
    res = d["launchRun"]
    if res["__typename"] != "LaunchRunSuccess":
        msg = (
            res.get("message")
            or "; ".join(e["message"] for e in res.get("errors", []))
            or res["__typename"]
        )
        raise DagsterUnavailable(f"Dagster did not start {job}: {msg[:300]}")
    return res["run"]["runId"]


def run(run_id: str) -> dict[str, Any]:
    """A run's state (QUEUED, STARTED, SUCCESS, FAILURE, CANCELED …) and its page in the Dagster UI."""
    d = _gql(
        """query($id: ID!) { runOrError(runId: $id) { __typename
                  ... on Run { runId status startTime endTime jobName } ... on RunNotFoundError { message } } }""",
        {"id": run_id},
    )
    res = d["runOrError"]
    if res["__typename"] != "Run":
        raise LookupError(res.get("message") or "No such run")
    return {**res, "url": f"{PUBLIC_URL}/runs/{run_id}"}


def group_url(group: str) -> str:
    """The asset graph of one group in the Dagster UI."""
    return f"{PUBLIC_URL}/locations/{LOCATION}/asset-groups/{group}"


def overview(tenant_id: str, jobs: set[str]) -> dict[str, Any]:
    """What Dagster holds for one organisation: its assets (with their dependencies, latest materialisation and the
    checks of it), its jobs' latest runs and its schedules. Assets are keyed under the organisation's id and ``jobs`` are
    its jobs by exact name (``orchestration/dagster/definitions.py``), so another organisation's never show."""
    names = sorted(jobs)
    # Dagster filters runs by one job name at a time: one aliased query per job, each its latest 20
    per_job = " ".join(
        f"j{i}: runsOrError(limit: 20, filter: {{pipelineName: $j{i}}}) "
        "{ ... on Runs { results { runId jobName status startTime endTime } } }"
        for i in range(len(names))
    )
    args = "".join(f", $j{i}: String!" for i in range(len(names)))
    d = _gql(
        """query($r: RepositorySelector!"""
        + args
        + """) {
             assetNodes { assetKey { path } groupName description isExecutable dependencyKeys { path }
               assetMaterializations(limit: 1) { timestamp runId }
               assetChecksOrError { ... on AssetChecks { checks { name
                 executionForLatestMaterialization { status } } } } }
             """
        + per_job
        + """
             schedulesOrError(repositorySelector: $r) { ... on Schedules { results { name cronSchedule
               executionTimezone pipelineName scheduleState { id status } } } } }""",
        {
            "r": {
                "repositoryLocationName": LOCATION,
                "repositoryName": "__repository__",
            },
            **{f"j{i}": n for i, n in enumerate(names)},
        },
    )
    mine = lambda job: job in jobs  # noqa: E731
    assets = []
    for a in d["assetNodes"]:
        path = a["assetKey"]["path"]
        if not path or path[0] != tenant_id:
            continue
        mat = (a.get("assetMaterializations") or [None])[0]
        checks = (a.get("assetChecksOrError") or {}).get("checks") or []
        assets.append(
            {
                "key": "/".join(path),
                "name": path[-1],
                "group": a["groupName"],
                "description": a["description"],
                "executable": a["isExecutable"],
                "deps": ["/".join(x["path"]) for x in a["dependencyKeys"]],
                "materialized_at": float(mat["timestamp"]) / 1000 if mat else None,
                "run_id": mat["runId"] if mat else None,
                "checks": [
                    {
                        "name": c["name"],
                        "status": (
                            c.get("executionForLatestMaterialization") or {}
                        ).get("status"),
                    }
                    for c in checks
                ],
            }
        )
    found = [
        r
        for i in range(len(names))
        for r in (d.get(f"j{i}") or {}).get("results") or []
        if mine(r["jobName"])
    ]
    runs = [
        {**r, "url": f"{PUBLIC_URL}/runs/{r['runId']}"}
        for r in sorted(found, key=lambda r: r["startTime"] or 0, reverse=True)
    ][:20]
    schedules = [
        {
            "name": s["name"],
            "cron": s["cronSchedule"],
            "timezone": s["executionTimezone"],
            "job": s["pipelineName"],
            "on": s["scheduleState"]["status"] == "RUNNING",
            "state_id": s["scheduleState"]["id"],
        }
        for s in (d["schedulesOrError"].get("results") or [])
        if mine(s["pipelineName"])
    ]
    return {"url": PUBLIC_URL, "assets": assets, "runs": runs, "schedules": schedules}


def set_schedule(name: str, on: bool, state_id: str | None) -> None:
    """Start or stop a schedule (Dagster's daemon then runs it, or no longer does)."""
    if on:
        d = _gql(
            """mutation($s: ScheduleSelector!) { startSchedule(scheduleSelector: $s) { __typename
                      ... on PythonError { message } ... on UnauthorizedError { message } } }""",
            {
                "s": {
                    "repositoryLocationName": LOCATION,
                    "repositoryName": "__repository__",
                    "scheduleName": name,
                }
            },
        )
        res = d["startSchedule"]
    else:
        d = _gql(
            """mutation($id: String!) { stopRunningSchedule(id: $id) { __typename
                      ... on PythonError { message } ... on UnauthorizedError { message } } }""",
            {"id": state_id},
        )
        res = d["stopRunningSchedule"]
    if res.get("message"):
        raise DagsterUnavailable(res["message"][:300])
