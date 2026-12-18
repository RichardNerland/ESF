"""Growth Lab Atlas long trade histories (bulk files on Harvard Dataverse) -> Parquet.

For the backtest (PRD section 9) we need exports by country x product x year for every country
over decades: HS92 from 1995 and SITC rev. 2 from 1962. HS12 (2012+) splits codes HS92 lumps
together, e.g. cashew in shell (080131) vs kernels (080132). The GraphQL API would take about 1,400
requests for that; the Growth Lab asks bulk users to use the downloads instead. Licence: CC0
(cite the Atlas when publishing).

File ids change with each dataset version, so they are resolved at run time from the Dataverse
dataset API and pinned in a manifest written next to the downloads (dataset DOI, version, file
ids, sizes). Product and country codes are read as text so leading zeros survive.

Disk: the bulk CSVs are large (the HS92 6-digit file is ~1 GB) and Parquet holds the same rows
in a fraction of the space. With `keep_raw: false` a CSV is deleted once its Parquet is written
and its row count recorded; Dataverse keeps the original. A rerun skips any table whose Parquet
was built from the same Dataverse version and file id (see `up_to_date`).

Outputs (Parquet + DuckDB views)
- atlas_hist_hs92_4, atlas_hist_hs92_6, atlas_hist_sitc_4: country x product x year
- atlas_hist_product_hs92, atlas_hist_product_sitc, atlas_hist_country: classifications
"""

from __future__ import annotations

import json
import logging
from pathlib import Path

import polars as pl

from esf import http
from esf.config import paths, settings

log = logging.getLogger(__name__)

TEXT_COLUMNS = ("country_iso3_code", "product_hs92_code", "product_hs12_code",
                "product_sitc_code", "code",
                "iso3_code", "parent_id", "product_id", "country_id")


def dataset_files(payload: dict) -> tuple[str, dict[str, dict]]:
    """Dataverse /api/datasets/:persistentId response -> (version, {file name: file info})."""
    latest = payload["data"]["latestVersion"]
    version = f"{latest['versionNumber']}.{latest['versionMinorNumber']}"
    files = {}
    for f in latest["files"]:
        df = f["dataFile"]
        # tabular ingest renames x.csv to x.tab; the original name is what the Atlas lists
        for name in {df.get("filename"), df.get("originalFileName")} - {None}:
            files[name] = {"id": df["id"], "size": df.get("originalFileSize") or df.get("filesize"),
                           "filename": df.get("filename")}
    return version, files


def resolve(cfg: dict, fetch_dataset) -> dict:
    """Manifest {table: {doi, version, file, id, size}} for every configured file."""
    manifest, cache = {}, {}
    for table, spec in cfg["files"].items():
        doi = cfg["datasets"][spec["dataset"]]
        if doi not in cache:
            cache[doi] = dataset_files(fetch_dataset(doi))
        version, files = cache[doi]
        if spec["file"] not in files:
            raise RuntimeError(f"{spec['file']} not in Dataverse dataset {doi} v{version}; "
                               f"files: {sorted(files)[:12]}...")
        manifest[table] = {"doi": doi, "version": version, "file": spec["file"],
                           **{k: files[spec["file"]][k] for k in ("id", "size")}}
    return manifest


def to_parquet(csv_path: Path, dest: Path) -> int:
    """Stream a bulk CSV to Parquet, codes as text. Returns the row count."""
    header = pl.read_csv(csv_path, n_rows=0).columns
    overrides = {c: pl.Utf8 for c in header if c in TEXT_COLUMNS}
    dest.parent.mkdir(parents=True, exist_ok=True)
    pl.scan_csv(csv_path, schema_overrides=overrides,
                infer_schema_length=10000).sink_parquet(dest)
    return pl.scan_parquet(dest).select(pl.len()).collect().item()


def up_to_date(new: dict, old: dict | None, parquet_exists: bool) -> bool:
    """A table needs no download when its Parquet came from the same Dataverse file version."""
    return (parquet_exists and old is not None and "rows" in old
            and all(old.get(k) == new[k] for k in ("doi", "version", "id")))


def run(*, refresh: bool = False, tables: list[str] | None = None) -> dict[str, Path]:
    cfg = settings()["atlas_history"]
    raw = paths().raw / "atlas_history"
    api = cfg["dataverse_api"]
    keep_raw = bool(cfg.get("keep_raw", True))
    manifest_path = raw / "manifest.json"
    previous = json.loads(manifest_path.read_text()) if manifest_path.exists() else {}

    def fetch_dataset(doi: str) -> dict:
        payload, _ = http.get_json_cached(f"{api}/datasets/:persistentId/", raw / "meta",
                                          params={"persistentId": doi}, refresh=refresh)
        return payload["body"]

    manifest = resolve(cfg, fetch_dataset)
    wanted = tables or list(manifest)
    out = {}
    for table in wanted:
        m = manifest[table]
        dest = paths().parquet / table / "data.parquet"
        if not refresh and up_to_date(m, previous.get(table), dest.exists()):
            m["rows"] = previous[table]["rows"]
            log.info("%s: up to date (v%s, %d rows)", table, m["version"], m["rows"])
            out[table] = dest
            continue
        csv_path = raw / f"v{m['version']}" / m["file"]
        http.download(f"{api}/access/datafile/{m['id']}", csv_path, refresh=refresh,
                      params={"format": "original"})
        if m["size"] and csv_path.stat().st_size != int(m["size"]):
            raise RuntimeError(f"{csv_path.name}: {csv_path.stat().st_size} bytes, "
                               f"Dataverse says {m['size']}; delete it and rerun")
        n = to_parquet(csv_path, dest)
        m["rows"] = n
        log.info("%s: %d rows from %s v%s (file %s)", table, n, m["doi"], m["version"], m["id"])
        out[table] = dest
        manifest_path.write_text(json.dumps({**previous, **manifest}, indent=2))
        if not keep_raw:
            csv_path.unlink()
            log.info("%s: deleted %s (Parquet holds it; keep_raw is false)", table, csv_path.name)
    manifest_path.write_text(json.dumps({**previous, **manifest}, indent=2))
    return out
