"""Acceptance 4: GL line -> batch -> document joins resolve; document checksums match the files."""

import hashlib

from data_demo.nerava.tests.conftest import q


def test_gl_line_to_batch_to_document(con):
    r = q(con, """SELECT g.entity_id, g.doc_no, g.batch_id, b.batch_id, d.doc_id, d.doc_type
                  FROM canon.fact_gl_line g JOIN meta.batch b ON b.batch_id = g.batch_id
                  JOIN canon.bridge_gl_document x ON x.entity_id = g.entity_id AND x.doc_no = g.doc_no AND x.fiscal_year = g.fiscal_year AND x.line_no = g.line_no
                  JOIN canon.fact_document d ON d.doc_id = x.doc_id AND d.version = x.version
                  WHERE g.period_id = '2026-10' AND g.mgmt_line = 'OPEX_INTERVENTION' AND g.wbs_id IS NOT NULL""")
    assert r and any(x[4].startswith("DOC-AFE-") for x in r) and any(x[5] == "shutdown_log" for x in r)
    kinds = {x[0] for x in q(con, "SELECT DISTINCT d.doc_type FROM canon.bridge_gl_document b JOIN canon.fact_document d USING (doc_id, version)")}
    assert {"afe_approval", "jv_statement", "mgmt_adjustment"} <= kinds
    assert q(con, "SELECT count(*) FROM canon.fact_gl_line g LEFT JOIN meta.batch b ON b.batch_id = g.batch_id WHERE b.batch_id IS NULL")[0][0] == 0


def test_document_checksums_match_files(params, con):
    root = params.root / "sources" / "doc"
    docs = q(con, "SELECT file_path, sha256_registered FROM canon.fact_document")
    assert len(docs) > 20
    for path, sha in docs:
        assert hashlib.sha256((root / path).read_bytes()).hexdigest() == sha, path
    types = {r[0] for r in q(con, "SELECT DISTINCT doc_type FROM canon.fact_document")}
    assert {"close_memo", "budget_assumptions", "afe_approval", "jv_statement", "shutdown_log", "pricing_approval", "variance_note",
            "data_contract", "mgmt_adjustment"} <= types


def test_documents_carry_seeded_ids(params, con):
    body = (params.root / "sources" / "doc" / q(con, "SELECT file_path FROM canon.fact_document WHERE doc_id = 'DOC-MVN-2026-10'")[0][0]).read_text()
    assert "468.0" in body and "431.0" in body and "INC-2026-UAEB-01" in body


def test_raw_batches_immutable(params, pipeline):
    from data_demo.nerava.pipeline.extract import verify_batches
    assert verify_batches(params) == []
