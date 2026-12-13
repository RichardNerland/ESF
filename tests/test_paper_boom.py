import polars as pl

from esf.rankings.paper_boom import node_id, score

CFG = {
    "production_window_years": 2,
    "processing_share": 0.5,
    "market_capture_cap": 0.25,
    "mirror_cif_to_fob": 0.9,
    "wood_density_t_per_m3": 0.5,
    "pruning": {"min_feedstock_tonnes": 1000, "max_current_target_export_share": 0.02,
                "min_target_unit_value_usd_per_t": 400},
}


def _fixture():
    geo = pl.DataFrame({
        "iso3": ["CIV", "GHA", "VNM"], "short_name": ["CIV", "GHA", "VNM"],
        "analysis_region": ["Western Africa", "Western Africa", "South-eastern Asia"],
        "is_lldc": [False, False, False], "is_africa_in_scope": [True, True, False],
        "fao_area_code": [107, 81, 237], "comtrade_code": [384, 288, 704],
    }, schema_overrides={"fao_area_code": pl.Int32})
    products = pl.DataFrame({
        "product_id": ["FAO:217", "HS:080132"], "name": ["RCN", "Kernels"],
        "fao_dataset": ["QCL", None], "fao_item_code": [217, None],
        "hs6": ["080131", "080132"], "unit_basis": ["t", "t"],
        "unit_value_override_usd_per_t": [None, None],
    }, schema_overrides={"fao_item_code": pl.Int32})
    templates = pl.DataFrame({
        "template_id": ["T001"], "feedstock_product_id": ["FAO:217"],
        "conversion_process": ["shelling"], "target_product_id": ["HS:080132"],
        "category": ["agro_processing"], "yield_t_per_t_feedstock": [0.2],
        "comparator_iso3": ["VNM"], "assumption_status": ["guess"], "notes": [None],
    })
    fao = pl.DataFrame({
        "dataset": ["QCL"] * 6, "fao_area_code": [107, 107, 81, 81, 237, 237],
        "item_code": [217] * 6, "element": ["Production"] * 6,
        "year": [2022, 2023] * 3, "value": [1e6, 1e6, 5e2, 5e2, 3e5, 3e5],
    }, schema_overrides={"fao_area_code": pl.Int32, "item_code": pl.Int32, "year": pl.Int32})
    # World kernel market: VNM 4bn reported; CIV reports nothing (mirror only); GHA small.
    trade = pl.DataFrame({
        "query_kind": ["reported", "reported", "mirror"],
        "flow": ["X", "X", "M"], "year": [2023] * 3,
        "reporter_code": [704, 288, 840], "partner_code": [0, 0, 384],
        "hs6": ["080132"] * 3, "value_usd": [4e9, 1e6, 5e7],
        "net_wgt_kg": [5e8, 1.25e5, 1.25e7],
    }, schema_overrides={"year": pl.Int32})
    wdi = pl.DataFrame({"iso3": ["CIV", "GHA"], "indicator": ["gdp_per_capita_usd"] * 2,
                        "year": [2023, 2023], "value": [2500.0, 2200.0]})
    return fao, trade, wdi, geo, products, templates


def test_score_math_and_pruning():
    nodes = score(*_fixture(), cfg=CFG)
    civ = nodes.filter(pl.col("iso3") == "CIV").row(0, named=True)
    unit_value = (4e9 + 1e6) / ((5e8 + 1.25e5) / 1000)
    assert abs(civ["unit_value_usd_per_t"] - unit_value) < 1e-6
    potential = 1e6 * 0.5 * 0.2 * unit_value
    assert abs(civ["potential_exports_usd"] - potential) < 1
    # CIV has no reported exports, so mirror * cif_to_fob is used.
    assert civ["current_exports_source"] == "mirror"
    assert abs(civ["current_target_exports_usd"] - 4.5e7) < 1
    capped = min(potential, 0.25 * (4e9 + 1e6))
    assert abs(civ["headroom_usd"] - (capped - 4.5e7)) < 1
    assert abs(civ["paper_boom_score"] - civ["headroom_usd"] / 2500) < 1e-6
    assert civ["status"] == "auto_generated" and civ["rank"] == 1
    assert civ["node_id"] == node_id("CIV", "T001")

    gha = nodes.filter(pl.col("iso3") == "GHA").row(0, named=True)
    assert gha["status"] == "pruned"
    assert "feedstock_below_threshold" in gha["prune_reasons"]
    assert gha["rank"] is None


def test_unit_value_override_and_dq_flags():
    fao, trade, wdi, geo, products, templates = _fixture()
    products = products.with_columns(
        pl.when(pl.col("product_id") == "HS:080132").then(1000.0).otherwise(None)
        .alias("unit_value_override_usd_per_t"))
    nodes = score(fao, trade, wdi, geo, products, templates, cfg=CFG)
    civ = nodes.filter(pl.col("iso3") == "CIV").row(0, named=True)
    assert civ["unit_value_usd_per_t"] == 1000.0
    assert civ["unit_value_source"] == "seed_override"
    assert "unit_value_is_seed_guess" in civ["dq_flags"]
    assert "exports_from_mirror" in civ["dq_flags"]
