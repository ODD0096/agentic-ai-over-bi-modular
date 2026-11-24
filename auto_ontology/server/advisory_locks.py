"""The one registry of Postgres advisory-lock keys used by the backend's background workers.

Every worker that lets only one process (of several replicas) do a job takes a session advisory lock with a key from
here, so two workers can never share a key by accident. Keys are per database in Postgres; they are still kept
distinct across databases so a move of a table never makes two workers collide. Two-key locks (classid, objid) use a
class from here and a per-object hash (e.g. one dashboard warm-up per tenant and dashboard).
"""

from __future__ import annotations

AI_REFRESH = 7_340_211  # packs/refresh.py: the per-minute data check (platform_store)
DESIGNED_DECKS = 7_340_212  # packs/designed.py: the deck runner queue (platform_store)
FORECAST_EXPLANATIONS = 7_340_213  # predict/explain.py: the explanation worker (platform_store)
PACK_REPORTS = 7_340_214  # packs/reports.py: weekly report schedules (platform_store; shared 7_340_212 before)
AI_REFRESH_WARM = 7_340_215  # packs/refresh.py: class of the per-dashboard warm-up lock (two-key form)
AUTOMATION_SCHEDULER = 7_340_216  # ecl_dashboard/automation.py (ecl_narrator; was 7_340_211 there, another database)
AGENT_TASKS = 7_340_377  # ecl_dashboard/agent_tasks.py: the agent task worker (ecl_narrator)
WORK_RUNTIME = 7_340_218  # work/runtime.py: the process runtime's outbox worker (platform_store)

# A key a worker used before it moved here. The new code takes it as well for a release, so a replica still running the
# old code (rolling deploy) and a new one never run the same worker at once.
LEGACY = {AUTOMATION_SCHEDULER: 7_340_211}

ALL = {k: v for k, v in dict(globals()).items() if k.isupper() and isinstance(v, int) and k not in ('ALL',)}
if len(set(ALL.values())) != len(ALL):  # pragma: no cover — a programming error, caught at import
    raise RuntimeError(f"Two workers share an advisory lock key: {ALL}")
