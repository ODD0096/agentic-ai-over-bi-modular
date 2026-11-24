-- Document files match their registered sha256; every GL-document link resolves to an existing document version.
SELECT 'checksum mismatch' AS issue, doc_id || ' v' || version AS key FROM canon.fact_document WHERE NOT coalesce(checksum_ok, false)
UNION ALL
SELECT 'dangling link', b.doc_id FROM canon.bridge_gl_document b LEFT JOIN canon.fact_document d USING (doc_id, version) WHERE d.doc_id IS NULL;
