"""Phase 2: PDF report benchmarks with mandatory provenance.

Extraction itself runs in datamint (datamint.ing) using the codebook rendered from
seeds/benchmark_codebook.yaml (`esf codebook`). Its exports are validated and loaded by
esf.extraction.benchmarks; every value must carry doc id, page number and a verbatim quote.
"""
