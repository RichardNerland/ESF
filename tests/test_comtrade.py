from esf.etl import comtrade


def _row(reporter, partner, cmd, value, flow="X", **kw):
    base = {"flowCode": flow, "refYear": 2023, "reporterCode": reporter, "partnerCode": partner,
            "cmdCode": cmd, "classificationCode": "H6", "primaryValue": value, "netWgt": 1000.0,
            "qty": 1000.0, "qtyUnitCode": 8, "isNetWgtEstimated": False, "isReported": True,
            "motCode": 0, "customsCode": "C00", "partner2Code": 0}
    base.update(kw)
    return base


def test_normalize_drops_breakdown_rows():
    rows = [_row(384, 0, "180100", 10.0), _row(384, 0, "180100", 5.0, motCode=1000),
            _row(384, 0, "180100", 5.0, customsCode="C01"), _row(384, 0, "180100", 1, partner2Code=4)]
    df = comtrade.normalize(rows, "reported")
    assert df.height == 1 and df["value_usd"].item() == 10.0


def test_mirror_splits_partners_when_preview_cap_hit():
    calls = []

    def fake_fetch(params):
        partners = params["partnerCode"].split(",")
        calls.append(partners)
        if len(partners) > 2:
            return [_row(1, 1, params["cmdCode"], 1.0, flow="M")] * comtrade.PREVIEW_CAP
        return [_row(840, int(p), params["cmdCode"], 1.0, flow="M") for p in partners]

    df = comtrade.fetch_mirror(fake_fetch, ["080132"], [2023], [1, 2, 3, 4, 5], uses_key=False)
    assert sorted(df["partner_code"].to_list()) == [1, 2, 3, 4, 5]
    assert calls[0] == ["1", "2", "3", "4", "5"] and len(calls) > 1


def test_reported_batches_one_year_per_preview_call():
    seen = []

    def fake_fetch(params):
        seen.append(params)
        return [_row(384, 0, c, 1.0) for c in params["cmdCode"].split(",")]

    df = comtrade.fetch_reported(fake_fetch, ["a00001", "a00002", "a00003"], [2022, 2023],
                                 uses_key=False, batch=2)
    assert all("," not in p["period"] for p in seen)
    assert len(seen) == 4 and df.height == 6


def test_all_hs6_one_call_per_reporter_and_partner_year():
    seen = []

    def fake_fetch(params):
        seen.append(params)
        flow = params["flowCode"]
        rows = [_row(params.get("reporterCode", 840), int(params["partnerCode"]), "080132", 1.0,
                     flow=flow)]
        rows.append(_row(840, 0, "0801", 9.0, flow=flow))  # non-HS6 rows are dropped later
        return rows

    df = comtrade.fetch_all_hs6(fake_fetch, [2022, 2023], [4, 8], [384], mirror=True)
    reported = [p for p in seen if p["flowCode"] == "X"]
    mirror = [p for p in seen if p["flowCode"] == "M"]
    assert len(reported) == 2 and all(p["period"] == "2022,2023" for p in reported)
    assert len(mirror) == 2 and {p["period"] for p in mirror} == {2022, 2023}
    assert all(p["cmdCode"] == "AG6" for p in seen)
    assert df.height == 8


def test_scope_auto_depends_on_key(monkeypatch):
    monkeypatch.delenv("COMTRADE_API_KEY", raising=False)
    monkeypatch.setattr(comtrade, "secret", lambda name: None)
    assert comtrade.resolve_scope({"scope": "auto"}) == "crosswalk"
    monkeypatch.setattr(comtrade, "secret", lambda name: "k")
    assert comtrade.resolve_scope({"scope": "auto"}) == "all_hs6_africa"


def test_all_hs6_splits_truncated_pages(monkeypatch):
    monkeypatch.setattr(comtrade, "row_cap", lambda uses_key: 3)
    seen = []

    def fake_fetch(params):
        seen.append(params)
        assert params["customsCode"] == "C00" and params["motCode"] == "0"
        if params["flowCode"] == "X":
            n = 3 if "," in str(params["period"]) else 1
            return [_row(params["reporterCode"], 0, f"0801{i:02d}", 1.0) for i in range(n)]
        reporters = str(params.get("reporterCode", "1,2,3,4")).split(",")
        if len(reporters) > 1:
            return [_row(1, 384, "080132", 1.0, flow="M")] * 3
        return [_row(int(reporters[0]), 384, "080132", 1.0, flow="M")]

    df = comtrade.fetch_all_hs6(fake_fetch, [2022, 2023], [1, 2, 3, 4], [384], mirror=True)
    reported = df.filter(df["query_kind"] == "reported")
    mirror = df.filter(df["query_kind"] == "mirror")
    assert reported.height == 8  # 4 reporters x 2 single-year calls
    assert mirror.height == 8 and sorted(set(mirror["reporter_code"])) == [1, 2, 3, 4]


def test_run_targeted_writes_its_own_table(monkeypatch):
    import polars as pl

    from esf.config import paths
    from esf.etl import comtrade

    calls = []

    def fake_fetch(params):
        calls.append(params)
        flow = params["flowCode"]
        return [{"flowCode": flow, "refYear": int(params["period"].split(",")[0]),
                 "reporterCode": 404 if flow == "X" else 276,
                 "partnerCode": 0 if flow == "X" else 404, "cmdCode": params["cmdCode"].split(",")[0],
                 "classificationCode": "H5", "primaryValue": 10.0, "netWgt": 5.0, "qty": 5.0,
                 "qtyUnitCode": 8, "isNetWgtEstimated": False, "isReported": True}]

    monkeypatch.setattr(comtrade, "make_fetcher", lambda refresh=False: (fake_fetch, True))
    dest = comtrade.run_targeted(["090111"], list(range(2008, 2022)), [404], "cbt")
    assert dest == paths().parquet / "cbt" / "data.parquet"
    df = pl.read_parquet(dest)
    assert set(df["query_kind"]) == {"reported", "mirror"}
    assert all(len(c["period"].split(",")) <= 12 for c in calls)   # 14 years -> 2 groups
    assert len(calls) == 4
    assert not (paths().parquet / "comtrade_hs6").exists()
