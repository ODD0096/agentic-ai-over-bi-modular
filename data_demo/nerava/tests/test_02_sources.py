"""Acceptance 2: nine distinguishable sources with contracts, timestamps, native IDs, independent extraction, mixed formats."""

from data_demo.nerava import settings
from data_demo.nerava.pipeline.extract import list_batches
from data_demo.nerava.tests.conftest import q


def test_registry_and_contracts():
    src = settings.sources()
    assert len(src) == 9
    for sid in src:
        c = settings.contract(sid)
        assert c["source_id"] == sid and c["tables"]
        for t, spec in c["tables"].items():
            assert spec["grain"] and spec["primary_key"] and spec["dedup"], (sid, t)


def test_mixed_formats_on_disk(params, pipeline):
    root = params.root / "sources"
    exts = {f.suffix for f in root.rglob("*") if f.is_file()}
    assert {".sqlite", ".parquet", ".csv", ".xlsx", ".json", ".md"} <= exts


def test_batches_have_lineage_metadata(params, pipeline):
    for sid in settings.sources():
        bs = [b for b in list_batches(params, sid) if b["status"] == "committed"]
        assert bs, sid
        for b in bs:
            for k in ("batch_id", "extracted_at", "ingested_at", "checksum", "schema_version", "row_counts", "high_water_mark"):
                assert b.get(k) is not None, (sid, k)
        # every source received an incremental or revised batch after the base batch
        assert len(bs) >= 2 and bs[1]["mode"] == "incremental", sid


def test_native_codes_differ_between_sources(con):
    rows = q(con, "SELECT source_id, native_code FROM mdm.map_entity WHERE master_id = 'NEG-003'")
    natives = {r[0]: r[1] for r in rows}
    assert len(set(natives.values())) >= 5, natives  # ERP 1200, HR ORG-AEOF, PROC PUR-AE-OF, CAPEX C003, COMM CO-1200, ...
    sup = q(con, "SELECT count(DISTINCT native_code) FROM mdm.map_supplier WHERE master_id = 'NEG-SUP-0001'")[0][0]
    assert sup == 2  # PROC S-##### and ERP 10-digit vendor number


def test_revisions_landed(params, pipeline, con):
    rev = pipeline["incremental"]["revisions"]
    assert {"erp_revision", "proc_revision", "capex_revision", "comm_revision", "prod_revision"} <= set(rev)
    r = rev["erp_revision"]
    kostl = q(con, "SELECT kostl FROM raw.erp_bseg WHERE bukrs = ? AND belnr = ? AND gjahr = ? AND buzei = ?", r["bukrs"], r["belnr"], r["gjahr"],
              r["buzei"])[0][0]
    assert kostl == r["to_kostl"]
    assert q(con, "SELECT max(record_version) FROM canon.fact_meter_reading")[0][0] == 2
    assert q(con, "SELECT count(*) FROM raw.hr_payroll_actual WHERE period = '2026-09' AND _package_version = '2'")[0][0] > 0


def test_independent_extraction_and_downtime(params, pipeline):
    from data_demo.nerava.pipeline import extract
    before = len(list_batches(params, "SRC-JV"))
    r = extract.ingest(params, only=["SRC-JV"], downtime=["SRC-JV"])
    assert r["batches"]["SRC-JV"]["status"] == "source_unavailable"
    assert len(list_batches(params, "SRC-JV")) == before + 1
    assert extract.ingest(params, only=["SRC-JV"], full=True)["batches"]["SRC-JV"]["status"] == "committed"  # source back
    # no new data -> no new batch for an untouched source (idempotent re-run)
    n = len(list_batches(params, "SRC-ERP"))
    assert extract.ingest(params, only=["SRC-ERP"])["batches"]["SRC-ERP"] is None
    assert len(list_batches(params, "SRC-ERP")) == n
