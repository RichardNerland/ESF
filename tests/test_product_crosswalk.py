import polars as pl
import pytest
from pydantic import ValidationError

from esf.dims.product_crosswalk import (
    ConversionTemplate,
    Product,
    all_hs6,
    check_against_references,
    load_products,
    load_templates,
)


def test_seeds_load_and_validate():
    products = load_products()
    templates = load_templates(products)
    assert products["product_id"].is_unique().all()
    assert templates["template_id"].is_unique().all()
    assert all(len(c) == 6 for c in all_hs6(products))


def test_product_rejects_bad_hs6():
    with pytest.raises(ValidationError):
        Product(product_id="HS:12345", product_kind="hs6", name="x", hs6="12345",
                unit_basis="t", mapping_confidence="verified")


def test_niche_needs_parent():
    with pytest.raises(ValidationError):
        Product(product_id="NICHE:X", product_kind="niche", name="x", unit_basis="t",
                mapping_confidence="guess")


def test_template_yield_required_unless_manual():
    with pytest.raises(ValidationError):
        ConversionTemplate(template_id="T", feedstock_product_id="a", conversion_process="p",
                           target_product_id="b", category="industrial",
                           assumption_status="guess")
    ConversionTemplate(template_id="T", feedstock_product_id="a", conversion_process="p",
                       target_product_id="b", category="novel",
                       assumption_status="needs_manual_market")


def test_reference_check_flags_unknown_codes():
    products = load_products()
    hs_ref = pl.DataFrame({"hs_code": ["080131"]})
    warnings = check_against_references(products, hs_ref, None)
    assert any("080132" in w for w in warnings)
    assert not any("HS 080131" in w for w in warnings)
