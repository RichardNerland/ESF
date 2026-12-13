"""FAOSTAT bulk download -> Parquet.

Uses the normalized bulk zips (one row per area x item x element x year). We keep all
areas, not just Africa, because world totals are needed for shares.
"""

from __future__ import annotations

import logging
import zipfile
from pathlib import Path

import polars as pl

from esf import http
from esf.config import paths, settings

log = logging.getLogger(__name__)

# Elements kept per dataset (matched on the English element name).
KEEP_ELEMENTS = {
    "QCL": {"Production", "Area harvested", "Yield"},
    "FO": {"Production", "Export quantity", "Export value"},
    "PP": {"Producer Price (USD/tonne)"},
}


def raw_dir() -> Path:
    d = paths().raw / "faostat"
    d.mkdir(parents=True, exist_ok=True)
    return d


def _member(zf: zipfile.ZipFile, suffix: str) -> str:
    for name in zf.namelist():
        if name.endswith(suffix):
            return name
    raise KeyError(f"no member ending with {suffix!r} in {zf.filename}")


def _strip_quote(col: str) -> pl.Expr:
    return pl.col(col).cast(pl.Utf8).str.strip_chars("'")


def normalize_csv(csv_path: Path, dataset: str, first_year: int) -> pl.LazyFrame:
    lf = pl.scan_csv(csv_path, infer_schema=False, encoding="utf8-lossy")
    cols = lf.collect_schema().names()
    item_cpc = "Item Code (CPC)" in cols
    lf = lf.filter(pl.col("Element").is_in(sorted(KEEP_ELEMENTS[dataset])))
    if "Months" in cols:  # producer prices carry a Months column; keep annual values
        lf = lf.filter(pl.col("Months") == "Annual value")
    return lf.select(
        pl.lit(dataset).alias("dataset"),
        pl.col("Area Code").cast(pl.Int32).alias("fao_area_code"),
        _strip_quote("Area Code (M49)").cast(pl.Int32, strict=False).alias("m49_code"),
        pl.col("Area").alias("area"),
        pl.col("Item Code").cast(pl.Int32).alias("item_code"),
        (_strip_quote("Item Code (CPC)") if item_cpc else pl.lit(None, pl.Utf8)).alias("item_cpc"),
        pl.col("Item").alias("item"),
        pl.col("Element Code").cast(pl.Int32).alias("element_code"),
        pl.col("Element").alias("element"),
        pl.col("Year").cast(pl.Int32).alias("year"),
        pl.col("Unit").alias("unit"),
        pl.col("Value").cast(pl.Float64, strict=False).alias("value"),
        pl.col("Flag").alias("flag"),
    ).filter(pl.col("year") >= first_year)


def area_codes_from_zip(zip_path: Path) -> pl.DataFrame:
    with zipfile.ZipFile(zip_path) as zf:
        data = zf.read(_member(zf, "_AreaCodes.csv"))
    df = pl.read_csv(data, infer_schema=False, encoding="utf8-lossy")
    return df.select(
        pl.col("Area Code").cast(pl.Int32, strict=False).alias("fao_area_code"),
        pl.col("M49 Code").str.strip_chars("'").cast(pl.Int32, strict=False).alias("m49_code"),
        pl.col("Area").alias("fao_area_name"),
    ).drop_nulls("fao_area_code")


def item_codes_from_zip(zip_path: Path, dataset: str) -> pl.DataFrame:
    with zipfile.ZipFile(zip_path) as zf:
        data = zf.read(_member(zf, "_ItemCodes.csv"))
    df = pl.read_csv(data, infer_schema=False, encoding="utf8-lossy")
    # Some rows are domain headers (e.g. "QC") rather than items; drop them.
    return df.select(
        pl.lit(dataset).alias("dataset"),
        pl.col("Item Code").cast(pl.Int32, strict=False).alias("item_code"),
        pl.col("Item").alias("item"),
    ).drop_nulls("item_code")


def run(refresh: bool = False) -> dict[str, Path]:
    cfg = settings()["faostat"]
    out_root = paths().parquet / "fao_production"
    written: dict[str, Path] = {}
    for dataset, filename in cfg["datasets"].items():
        url = f"{cfg['bulk_base_url']}/{filename}"
        zip_path = http.download(url, raw_dir() / filename, refresh=refresh)
        extract_dir = raw_dir() / dataset
        extract_dir.mkdir(exist_ok=True)
        with zipfile.ZipFile(zip_path) as zf:
            member = _member(zf, "_All_Data_(Normalized).csv")
            csv_path = extract_dir / Path(member).name
            if refresh or not csv_path.exists():
                zf.extract(member, extract_dir)
        lf = normalize_csv(csv_path, dataset, cfg["first_year"])
        dest = out_root / f"dataset={dataset}" / "data.parquet"
        dest.parent.mkdir(parents=True, exist_ok=True)
        lf.drop("dataset").sink_parquet(dest)
        n = pl.scan_parquet(dest).select(pl.len()).collect().item()
        log.info("FAOSTAT %s -> %s (%d rows)", dataset, dest, n)
        written[dataset] = dest

        items = item_codes_from_zip(zip_path, dataset)
        items_dest = paths().parquet / "fao_items" / f"dataset={dataset}" / "data.parquet"
        items_dest.parent.mkdir(parents=True, exist_ok=True)
        items.drop("dataset").write_parquet(items_dest)
    return written


def area_codes(refresh: bool = False) -> pl.DataFrame:
    """FAO area code <-> M49 (from the QCL zip; FO uses the same codes)."""
    cfg = settings()["faostat"]
    filename = cfg["datasets"]["QCL"]
    zip_path = http.download(f"{cfg['bulk_base_url']}/{filename}", raw_dir() / filename,
                             refresh=refresh)
    return area_codes_from_zip(zip_path)
