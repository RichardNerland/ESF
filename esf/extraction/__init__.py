"""Phase 2: PDF report benchmarks with mandatory provenance.

Extraction runs through Claude sub-agents, one per report (tools/extraction/extract_brief.md),
using the codebook rendered from seeds/benchmark_codebook.yaml (`esf codebook`). Their CSVs are
validated and loaded by esf.extraction.benchmarks; every value must carry doc id, page number and a verbatim quote.
"""
