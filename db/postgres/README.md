# Operational / HITL store (Phases 2-4)

PostgreSQL + pgvector. Migrations for `venture_nodes`, `botec_parameters`, `human_markups`,
`report_documents` / `report_chunks` / `extracted_benchmarks`, and the `v_effective_botec`
view will live here. Phase 1 writes only to DuckDB/Parquet; `paper_boom_candidates.node_id`
is the deterministic UUID that `venture_nodes.node_id` will reuse.
