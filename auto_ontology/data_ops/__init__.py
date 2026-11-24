"""Data Operations: business-data movement from source systems into the warehouse (Data Integration spec v1.1 §5–§8).

Separate from metadata ingestion (``ingestion_service``) and document ingestion (``harness/rag``): this package moves
financial facts. First pipeline: Qarnet's simulated SAP general ledger → raw → silver → candidate ``pl_actual``.
"""
