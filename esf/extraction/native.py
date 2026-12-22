"""Convert a figure a report states in local currency, or per m3, into the codebook's unit.

An extraction row may leave `value` blank and give the figure as printed instead:
- native_value: the number as printed (e.g. 287050)
- native_currency: ISO 4217 code of that number (XOF, KES, EUR, ...); USD or blank = no FX
- native_per: denominator of the printed figure for per-quantity fields: t, kg or m3
  (blank for totals such as mes_capex_usd)
- density_t_per_m3: density stated in the report, if any; else wood_form names a row of
  seeds/wood_densities.csv

The loader then computes value = native_value / lcu_per_usd(currency, data_year) / tonnes
per denominator unit, and records the arithmetic on the row. Exchange rates are WDI
PA.NUS.FCRF (official rate, LCU per USD, period average) for the country that seeds/
currencies.csv maps the currency to. A currency is refused for years before its current
unit existed (valid_from_year), because WDI states the whole series in the current unit.
"""

from __future__ import annotations

from dataclasses import dataclass

import polars as pl

from esf.config import SEEDS_DIR, paths

PER_UNITS = {"t", "kg", "m3"}


@dataclass(frozen=True)
class Tables:
    fx: dict[tuple[str, int], float]          # (wdi iso3, year) -> LCU per USD
    currencies: dict[str, tuple[str, int]]    # code -> (wdi iso3, valid_from_year)
    densities: dict[str, float]               # wood_form -> t per m3


def load_tables() -> Tables:
    cur = pl.read_csv(SEEDS_DIR / "currencies.csv", infer_schema=False)
    dens = pl.read_csv(SEEDS_DIR / "wood_densities.csv", infer_schema=False)
    wdi = paths().parquet / "wdi" / "data.parquet"
    fx = {}
    if wdi.exists():
        rates = pl.read_parquet(wdi).filter(pl.col("indicator") == "lcu_per_usd")
        fx = {(r["iso3"], r["year"]): r["value"] for r in rates.iter_rows(named=True)}
    return Tables(
        fx=fx,
        currencies={r["currency"]: (r["wdi_iso3"], int(r["valid_from_year"] or 0))
                    for r in cur.iter_rows(named=True)},
        densities={r["wood_form"]: float(r["density_t_per_m3"]) for r in dens.iter_rows(named=True)},
    )


def lcu_per_usd(currency: str, year: int, tables: Tables) -> tuple[float, str]:
    if currency not in tables.currencies:
        raise ValueError(f"currency {currency!r} not in seeds/currencies.csv")
    iso3, valid_from = tables.currencies[currency]
    if year < valid_from:
        raise ValueError(f"{currency} figure for {year}: WDI states {iso3} rates in the unit "
                         f"introduced in {valid_from}; an older unit cannot be converted")
    rate = tables.fx.get((iso3, year))
    if rate is None:
        raise ValueError(f"no WDI PA.NUS.FCRF rate for {iso3} {year} (run `esf wdi`)")
    return rate, f"{rate:.4g} {currency}/USD (WDI PA.NUS.FCRF {iso3} {year})"


def tonnes_per_unit(per: str, density: float | None) -> tuple[float, str]:
    if per == "t":
        return 1.0, ""
    if per == "kg":
        return 0.001, "per kg -> per t (x1000)"
    if per == "m3":
        if density is None:
            raise ValueError("per-m3 figure needs density_t_per_m3 or a known wood_form")
        return density, f"per m3 -> per t at {density:g} t/m3"
    raise ValueError(f"native_per {per!r} not one of {sorted(PER_UNITS)}")


def convert(native_value: float, currency: str | None, per: str | None, year: int | None,
            density: float | None, tables: Tables) -> tuple[float, str]:
    """(value in codebook units, explanation). Raises ValueError when it cannot convert."""
    steps = [f"converted from {native_value:g} {currency or 'USD'}"
             + (f"/{per}" if per else "")]
    value = native_value
    if currency and currency != "USD":
        if year is None:
            raise ValueError("currency conversion needs data_year")
        rate, why = lcu_per_usd(currency, year, tables)
        value /= rate
        steps.append(why)
    if per:
        tonnes, why = tonnes_per_unit(per, density)
        value /= tonnes
        if why:
            steps.append(why)
    return value, "; ".join(steps)


def density_for(row: dict, tables: Tables) -> float | None:
    if row.get("density_t_per_m3"):
        return float(row["density_t_per_m3"])
    form = row.get("wood_form")
    if form:
        if form not in tables.densities:
            raise ValueError(f"wood_form {form!r} not in seeds/wood_densities.csv")
        return tables.densities[form]
    return None
