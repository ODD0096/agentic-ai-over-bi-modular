"""Acceptance 12: no UI, web app, API, agent/AI, notification or workflow code is part of this package."""

import ast

from data_demo.nerava.tests.conftest import ROOT

FORBIDDEN_IMPORTS = {"fastapi", "flask", "starlette", "streamlit", "dash", "anthropic", "openai", "langchain", "smtplib", "requests", "httpx"}


def test_no_ui_or_agent_code():
    files = [f for f in ROOT.rglob("*") if f.is_file() and "runtime" not in f.parts and "__pycache__" not in f.parts]
    assert not [f for f in files if f.suffix in {".tsx", ".jsx", ".ts", ".js", ".html", ".css", ".vue"}]
    for f in (x for x in files if x.suffix == ".py"):
        tree = ast.parse(f.read_text())
        for node in ast.walk(tree):
            if isinstance(node, ast.Import):
                names = {a.name.split(".")[0] for a in node.names}
            elif isinstance(node, ast.ImportFrom):
                names = {(node.module or "").split(".")[0]}
            else:
                continue
            assert not (names & FORBIDDEN_IMPORTS), (f, names)


def test_metric_catalog_queries_run(con):
    import yaml

    from data_demo.nerava import settings
    from data_demo.nerava.pipeline.reconcile import run_sql
    for m in yaml.safe_load((settings.CONFIG_DIR / "metrics.yaml").read_text())["metrics"]:
        cols, rows = run_sql(con, (settings.PKG_DIR / m["formula_ref"]).read_text(),
                             {"period": "2026-10", "version": "BUD-2026", "deck": "LE26Q2", "since": "2026-06-12", "threshold": 5.0})
        assert rows, m["id"]
