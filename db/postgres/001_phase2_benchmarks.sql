-- Phase 2 operational store: report registry and cited benchmarks.
-- Mirrors the Parquet tables written by esf.extraction.benchmarks; Phase 4 adds
-- venture_nodes, botec_parameters, human_markups and v_effective_botec.

CREATE TABLE IF NOT EXISTS report_documents (
    doc_id       TEXT PRIMARY KEY,
    title        TEXT NOT NULL,
    publisher    TEXT,
    category     TEXT CHECK (category IN ('impact_investor', 'dfi', 'comparator', 'other')),
    pub_year     INT,
    url          TEXT,
    local_file   TEXT,
    sha256       TEXT,
    status       TEXT NOT NULL DEFAULT 'to_collect',
    notes        TEXT
);

CREATE TABLE IF NOT EXISTS extracted_benchmarks (
    benchmark_id          BIGSERIAL PRIMARY KEY,
    source_doc_id         TEXT NOT NULL REFERENCES report_documents(doc_id),
    page_num              INT  NOT NULL CHECK (page_num >= 1),
    verbatim_quote        TEXT NOT NULL CHECK (length(verbatim_quote) >= 8),
    parameter_name        TEXT NOT NULL,
    value                 DOUBLE PRECISION NOT NULL,
    unit                  TEXT NOT NULL,
    extraction_confidence REAL NOT NULL CHECK (extraction_confidence BETWEEN 0 AND 1),
    extractor             TEXT NOT NULL CHECK (extractor IN ('datamint', 'manual', 'agent')),
    basis                 TEXT CHECK (basis IN ('observed', 'modelled', 'scenario')),
    borrower              TEXT,
    extraction_run        TEXT,
    country_iso3          TEXT,
    commodity             TEXT,
    conversion_process    TEXT,
    data_year             INT,            -- start year when the source gives a period
    data_period           TEXT,           -- original multi-year text, e.g. '2015-2016'
    scale_note            TEXT,
    extractor_reasoning   TEXT,
    number_in_quote       BOOLEAN,
    quote_on_stated_page  BOOLEAN,       -- NULL when the PDF was not available to check
    source_file           TEXT,
    loaded_at             TIMESTAMPTZ NOT NULL DEFAULT now()
);

-- pgvector chunk store for semantic search over reports (populated later).
-- CREATE EXTENSION IF NOT EXISTS vector;
-- CREATE TABLE report_chunks (doc_id TEXT REFERENCES report_documents, page_num INT,
--                             text TEXT, embedding vector(1024));
