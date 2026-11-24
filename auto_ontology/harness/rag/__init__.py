"""Enterprise document knowledge for the harness: sources, documents, ACL, chunks and retrieval.

Same Postgres + pgvector as the catalog's ``vdb`` schema, its own logical collection (schema ``harness_rag``),
the existing embedding client (``utils.embedding``) and reranker client (``utils.rerank``). See ADR-04..08.
"""
