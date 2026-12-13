"""dim_product_crosswalk and conversion_templates, validated with Pydantic.

Seeds live in seeds/*.csv so analysts can edit them in a spreadsheet and review diffs in git.
"""

from __future__ import annotations

import re
from typing import Literal

import polars as pl
from pydantic import BaseModel, field_validator, model_validator

from esf.config import SEEDS_DIR

ProductKind = Literal["fao_item", "fao_forestry_item", "hs6", "niche"]


class Product(BaseModel):
    product_id: str
    product_kind: ProductKind
    name: str
    fao_dataset: str | None = None
    fao_item_code: int | None = None
    hs6: str | None = None
    parent_product_id: str | None = None
    unit_basis: str
    mapping_confidence: Literal["verified", "guess"]
    # Niche splits inherit the parent HS6 bucket's market data, whose unit value can be far
    # off (e.g. CNSL inside 1302.19 plant extracts). An override replaces it in scoring.
    unit_value_override_usd_per_t: float | None = None
    notes: str | None = None

    @field_validator("hs6")
    @classmethod
    def _hs6(cls, v: str | None) -> str | None:
        if v is not None and not re.fullmatch(r"\d{6}", v):
            raise ValueError(f"hs6 must be 6 digits, got {v!r}")
        return v

    @model_validator(mode="after")
    def _kind_fields(self) -> Product:
        prefix = {"fao_item": "FAO:", "fao_forestry_item": "FO:", "hs6": "HS:", "niche": "NICHE:"}
        if not self.product_id.startswith(prefix[self.product_kind]):
            raise ValueError(f"{self.product_id}: id prefix does not match kind")
        if self.product_kind in ("fao_item", "fao_forestry_item") and self.fao_item_code is None:
            raise ValueError(f"{self.product_id}: FAO products need fao_item_code")
        if self.product_kind == "hs6" and self.hs6 is None:
            raise ValueError(f"{self.product_id}: hs6 products need hs6")
        if self.product_kind == "niche" and not self.parent_product_id:
            raise ValueError(f"{self.product_id}: niche splits need parent_product_id")
        return self


class ConversionTemplate(BaseModel):
    template_id: str
    feedstock_product_id: str
    conversion_process: str
    target_product_id: str
    category: Literal["industrial", "non_food", "novel", "agro_processing"]
    yield_t_per_t_feedstock: float | None = None
    comparator_iso3: str | None = None
    assumption_status: Literal["guess", "benchmarked", "needs_manual_market"]
    notes: str | None = None

    @model_validator(mode="after")
    def _yield(self) -> ConversionTemplate:
        y = self.yield_t_per_t_feedstock
        if self.assumption_status != "needs_manual_market" and (y is None or not 0 < y <= 1.5):
            raise ValueError(f"{self.template_id}: yield must be in (0, 1.5]")
        return self


def _read_seed(name: str) -> list[dict]:
    df = pl.read_csv(SEEDS_DIR / name, infer_schema=False)
    rows = df.to_dicts()
    return [{k: (v if v not in ("", None) else None) for k, v in r.items()} for r in rows]


def load_products() -> pl.DataFrame:
    products = [Product.model_validate(r) for r in _read_seed("product_crosswalk.csv")]
    ids = [p.product_id for p in products]
    if len(ids) != len(set(ids)):
        raise ValueError("duplicate product_id in product_crosswalk.csv")
    known = set(ids)
    for p in products:
        if p.parent_product_id and p.parent_product_id not in known:
            raise ValueError(f"{p.product_id}: unknown parent {p.parent_product_id}")
    return pl.DataFrame([p.model_dump() for p in products],
                        schema_overrides={"fao_item_code": pl.Int32})


def load_templates(products: pl.DataFrame | None = None) -> pl.DataFrame:
    products = products if products is not None else load_products()
    known = set(products["product_id"])
    templates = [ConversionTemplate.model_validate(r) for r in _read_seed("conversion_templates.csv")]
    for t in templates:
        for pid in (t.feedstock_product_id, t.target_product_id):
            if pid not in known:
                raise ValueError(f"{t.template_id}: unknown product {pid}")
    return pl.DataFrame([t.model_dump() for t in templates])


def all_hs6(products: pl.DataFrame) -> list[str]:
    return sorted(products.filter(pl.col("hs6").is_not_null())["hs6"].unique().to_list())


def check_against_references(
    products: pl.DataFrame, hs_ref: pl.DataFrame | None, fao_items: pl.DataFrame | None
) -> list[str]:
    """Warnings for codes that do not exist in the published code lists."""
    warnings: list[str] = []
    if hs_ref is not None:
        known = set(hs_ref["hs_code"])
        for code in all_hs6(products):
            if code not in known:
                warnings.append(f"HS {code} not in Comtrade HS reference")
    if fao_items is not None:
        known = set(fao_items["item_code"].to_list())
        for row in products.filter(pl.col("fao_item_code").is_not_null()).iter_rows(named=True):
            if row["fao_item_code"] not in known:
                warnings.append(f"FAO item {row['fao_item_code']} ({row['product_id']}) not found")
    return warnings
