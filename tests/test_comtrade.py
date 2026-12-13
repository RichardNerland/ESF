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
