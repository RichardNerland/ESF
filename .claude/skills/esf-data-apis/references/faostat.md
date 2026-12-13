# FAOSTAT bulk downloads (bulks-faostat.fao.org)

Loader: `esf/etl/faostat.py`. No key, no pagination. Measured 2026-12-13.

- `GET /production/datasets_E.json` lists every dataset with its `FileLocation`, `FileSize` and
  `DateUpdate`. Use it to find a new dataset's zip name.
- Each `<Name>_E_All_Data_(Normalized).zip` holds the data CSV plus `_AreaCodes.csv`,
  `_ItemCodes.csv`, `_Elements.csv` and `_Flags.csv`. The data CSV is large (QCL is 545 MB
  unzipped), so it is extracted to disk and scanned lazily with Polars, never loaded whole.
- Quirks:
  - M49 and CPC codes carry a leading apostrophe (`'004`); strip it.
  - `_ItemCodes.csv` contains domain header rows (`QC`, `QD`, ...) mixed with integer item
    codes. Cast with `strict=False` and drop the nulls.
  - Area codes ≥ 5000 are regional aggregates. Several FAO codes can share one M49 (China
    aggregates); `dim_geography` keeps the lowest area code per M49.
  - Prices (PP) have a `Months` column; keep `Annual value`.
  - Flags: `A` official, `E` estimated, `I` imputed, `X` from an international organisation.
    Implausible "official" values exist (Central African Republic coffee), so cross-check
    against trade.
- The faostatservices.fao.org REST API exists, but the bulk files are simpler and complete; prefer them.
- Refresh cadence: check `DateUpdate` quarterly; `make refresh` re-downloads.
