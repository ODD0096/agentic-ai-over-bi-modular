"""Move the stored data of the FP&A cockpit module into Budgeting & FP&A (owner, 20 Nov 2026: one module package, one
engine; the cockpit is Budgeting & FP&A's cockpit part).

What changes (idempotent: a second run changes nothing):
- process templates: each one of the module gets a new published version naming Budgeting & FP&A (versions are
  append-only: the earlier ones keep what they said, and running processes keep their version);
- platform store: process templates (``module_id``), work items (``module_id``), workspaces
  (``module_refs``), the organisations' module lists (``tenant_setup.modules``) and module settings, and the agent runs
  of ``fpa_cockpit.scenario_agent`` (now ``budgeting_fpa.scenario_agent``);
- catalog store: the registered metrics (``metric.module``) and their versions (``definition.module``);
- the predict data volume: the forecast engine's models move from <tenant>/fpa_cockpit/ to
  <tenant>/budgeting_fpa/cockpit/ (fpa/cockpit/forecasting.py ``artifact_path``).
Audit rows keep what they recorded (the audit kind ``fpa_cockpit_scenario`` stays as written). Run it after the code
that knows the merged module is deployed: a new version validates only once the organisation uses Budgeting & FP&A.

    python -m scripts.migrate_fpa_cockpit            # report and apply
    python -m scripts.migrate_fpa_cockpit --dry-run  # report only
"""

from __future__ import annotations

import argparse
import shutil
from pathlib import Path

import psycopg

OLD, NEW = "fpa_cockpit", "budgeting_fpa"
OLD_AGENT, NEW_AGENT = "fpa_cockpit.scenario_agent", "budgeting_fpa.scenario_agent"

PLATFORM = [
    ("process templates", "UPDATE process_template SET module_id=%(new)s WHERE module_id=%(old)s"),
    ("work items", "UPDATE work_item SET module_id=%(new)s WHERE module_id=%(old)s"),
    ("workspaces",
     "UPDATE work_project SET module_refs=array(SELECT DISTINCT unnest(array_replace(module_refs, %(old)s, %(new)s))) "
     "WHERE %(old)s = ANY(module_refs)"),
    ("organisation module lists",
     "UPDATE tenant_setup SET modules=(SELECT to_jsonb(array(SELECT DISTINCT CASE WHEN x=%(old)s THEN %(new)s ELSE x END "
     "FROM jsonb_array_elements_text(modules) x))) WHERE modules ? %(old)s"),
    ("module settings (no row of the package yet)",
     "UPDATE org_module_setting o SET module_id=%(new)s WHERE module_id=%(old)s AND NOT EXISTS "
     "(SELECT 1 FROM org_module_setting n WHERE n.tenant_id=o.tenant_id AND n.module_id=%(new)s)"),
    ("module settings (the package's row kept)", "DELETE FROM org_module_setting WHERE module_id=%(old)s"),
    ("agent runs", "UPDATE ai_agent_run SET agent_id=%(new_agent)s WHERE agent_id=%(old_agent)s"),
    ("agent settings", "UPDATE org_agent_setting SET agent_id=%(new_agent)s WHERE agent_id=%(old_agent)s"),
    ("agent tool denials", "UPDATE agent_tool_denial SET agent_id=%(new_agent)s WHERE agent_id=%(old_agent)s"),
]
CATALOG = [
    ("metrics", "UPDATE metric SET module=%(new)s WHERE module=%(old)s"),
    ("metric versions",
     "UPDATE metric_version SET definition=jsonb_set(definition, '{module}', to_jsonb(%(new)s::text)) "
     "WHERE definition->>'module'=%(old)s"),
]
ARGS = {"old": OLD, "new": NEW, "old_agent": OLD_AGENT, "new_agent": NEW_AGENT}


def _run(dsn: str, steps: list[tuple[str, str]], dry: bool) -> None:
    with psycopg.connect(dsn) as c:
        for label, sql in steps:
            try:
                with c.transaction():
                    n = c.execute(sql, ARGS).rowcount
                    print(f"  {label}: {n} row(s)")
                    if dry:
                        raise _DryRun
            except _DryRun:
                pass
            except psycopg.errors.UndefinedTable:
                print(f"  {label}: table not there, nothing to move")


class _DryRun(Exception):
    pass


def _templates(dry: bool) -> None:
    """A new published version of every process template whose latest version names the old module."""
    from auto_ontology.server import tenancy
    from auto_ontology.server.work import permissions, store, templates

    rows = store.q("SELECT t.tenant_id, t.id, t.code, v.definition FROM process_template t "
                   "JOIN process_template_version v ON v.id = t.latest_version_id WHERE v.definition->>'module_id' = %s",
                   (OLD,))
    for r in rows:
        tid = r["tenant_id"]
        admin = next((u for u in sorted(tenancy.people_of(tid))
                      if "process:publish" in permissions.permissions_of(tid, u)), None)
        print(f"  process {r['code']} ({tid}): new version naming {NEW}" + ("" if admin else ": no administrator found"))
        if dry or not admin:
            continue
        defn = {k: v for k, v in r["definition"].items() if k != "version"} | {"module_id": NEW}
        t = templates.get_template(tid, r["id"])
        saved = templates.save_draft(tid, admin, r["id"], defn, t["draft_rev"])
        templates.publish(tid, admin, r["id"], "The FP&A cockpit is part of Budgeting & FP&A (20 Nov 2026).",
                          saved["draft_rev"])


def _artifacts(root: Path, dry: bool) -> None:
    for tenant in sorted(p for p in root.iterdir() if p.is_dir()) if root.exists() else []:
        src = tenant / OLD
        if not src.is_dir():
            continue
        dst = tenant / NEW / "cockpit"
        files = [f for f in src.iterdir() if f.is_file()]
        print(f"  models of {tenant.name}: {len(files)} file(s) to {dst}")
        if dry:
            continue
        dst.mkdir(parents=True, exist_ok=True)
        for f in files:
            if not (dst / f.name).exists():
                shutil.move(str(f), dst / f.name)
        if not any(src.iterdir()):
            src.rmdir()


def main() -> None:
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("--dry-run", action="store_true")
    dry = ap.parse_args().dry_run
    from auto_ontology.server import tenancy
    from auto_ontology.server.packs import tenantdb
    from auto_ontology.server.predict import dataset

    print("platform store:")
    _run(tenancy._dsn(tenancy.DB), PLATFORM, dry)  # noqa: SLF001
    print("process templates:")
    _templates(dry)
    print("catalog store:")
    _run(tenantdb._catalog_dsn(), CATALOG, dry)  # noqa: SLF001
    print("predict data volume:")
    _artifacts(Path(dataset.DATA_ROOT), dry)
    print("dry run: nothing changed" if dry else "done")


if __name__ == "__main__":
    main()
