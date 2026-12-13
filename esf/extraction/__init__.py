"""Phase 2: PDF report ETL (PyMuPDF/Marker + structured LLM extraction).

Every extracted number must carry source_doc_id, page_num, extraction_confidence and
verbatim_quote; Pydantic rejects uncited values. Output lands in Postgres (db/postgres).
"""
