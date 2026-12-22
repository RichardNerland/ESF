"""Survivorship estimates for the attempts log (PRD section 9.4), v0.

Two lists record attempts in very different ways:
- list A, DFI commitments: written at financing, before the outcome, so failures stay on it;
- list B, reports and targeted searches: operators named in studies and case histories, which
  over-represent survivors and famous failures.

Within a stratum (family x region x decade), if the lists were independent, the overlap m
between them gives Chapman's estimate of the total number of attempts:
    N = (nA + 1)(nB + 1) / (m + 1) - 1,   var = (nA+1)(nB+1)(nA-m)(nB-m) / ((m+1)^2 (m+2)).
The lists are not truly independent (a DFI-financed plant is more likely to be written up), which
biases N down; the estimate is a floor, reported with that caveat. `detection_weight` =
N / observed is the factor by which a stratum's documented attempts understate the true number.
"""

from __future__ import annotations

import math

import polars as pl


def chapman(n_a: int, n_b: int, m: int) -> tuple[float, float]:
    """(N, standard error). Requires 0 <= m <= min(n_a, n_b)."""
    if not 0 <= m <= min(n_a, n_b):
        raise ValueError(f"overlap {m} outside [0, min({n_a}, {n_b})]")
    n = (n_a + 1) * (n_b + 1) / (m + 1) - 1
    var = (n_a + 1) * (n_b + 1) * (n_a - m) * (n_b - m) / ((m + 1) ** 2 * (m + 2))
    return n, math.sqrt(var)


def list_of(source_types: str) -> tuple[bool, bool]:
    """'+'-joined source types -> (on list A, on list B)."""
    types = source_types.split("+")
    return ("dfi_commitment" in types,
            any(t == "report_operator" or t.startswith("search_") for t in types))


def estimate(attempts: pl.DataFrame, region_of: dict[str, str]) -> pl.DataFrame:
    """attempts (with source_types, start_year, country_iso3) -> one row per stratum."""
    rows: dict[tuple, dict] = {}
    for r in attempts.filter(pl.col("country_iso3").is_not_null()
                             & pl.col("start_year").is_not_null()).iter_rows(named=True):
        key = (r["family"], region_of.get(r["country_iso3"], "unknown"),
               r["start_year"] // 10 * 10)
        a, b = list_of(r["source_types"])
        s = rows.setdefault(key, {"n_a": 0, "n_b": 0, "m": 0, "observed": 0, "failed_a": 0,
                                  "failed_b_only": 0})
        s["observed"] += 1
        s["n_a"] += a
        s["n_b"] += b
        s["m"] += a and b
        failed = r["ended"] in ("discontinued", "cancelled", "closed", "never_built")
        s["failed_a"] += a and failed
        s["failed_b_only"] += b and not a and failed
    out = []
    for (family, region, decade), s in sorted(rows.items()):
        n_hat, se = chapman(s["n_a"], s["n_b"], s["m"])
        out.append({"family": family, "region": region, "decade": decade, **s,
                    "n_hat": n_hat, "n_hat_se": se,
                    "detection_weight": n_hat / s["observed"],
                    "estimable": s["m"] > 0})
    return pl.DataFrame(out)
