from esf.etl.references import parse_comtrade_reporters, parse_m49_html

M49_HTML = """
<table id="downloadTableEN"><thead><tr><td>Global Code</td><td>Global Name</td><td>Region Code</td>
<td>Region Name</td><td>Sub-region Code</td><td>Sub-region Name</td><td>Intermediate Region Code</td>
<td>Intermediate Region Name</td><td>Country or Area</td><td>M49 Code</td><td>ISO-alpha2 Code</td>
<td>ISO-alpha3 Code</td><td>LDC</td><td>LLDC</td><td>SIDS</td></tr></thead><tbody>
<tr><td>001</td><td>World</td><td>002</td><td>Africa</td><td>202</td><td>Sub-Saharan Africa</td>
<td>011</td><td>Western Africa</td><td>Burkina Faso</td><td>854</td><td>BF</td><td>BFA</td>
<td>x</td><td>x</td><td> </td></tr>
<tr><td>001</td><td>World</td><td>019</td><td>Americas</td><td>419</td><td>Latin America</td>
<td></td><td></td><td>Brazil</td><td>076</td><td>BR</td><td>BRA</td><td></td><td></td><td></td></tr>
</tbody></table>
"""


def test_parse_m49_html():
    df = parse_m49_html(M49_HTML)
    assert df.height == 2
    bfa = df.filter(df["iso3"] == "BFA").row(0, named=True)
    assert bfa["m49_code"] == 854
    assert bfa["is_ldc"] and bfa["is_lldc"] and not bfa["is_sids"]
    assert bfa["intermediate_region_name"] == "Western Africa"
    bra = df.filter(df["iso3"] == "BRA").row(0, named=True)
    assert bra["m49_code"] == 76 and bra["intermediate_region_name"] is None


def test_parse_comtrade_reporters_flags_groups_and_expired():
    payload = {"results": [
        {"reporterCode": 842, "reporterCodeIsoAlpha3": "USA", "reporterDesc": "USA",
         "isGroup": False},
        {"reporterCode": 841, "reporterCodeIsoAlpha3": "USA", "reporterDesc": "USA old",
         "isGroup": False, "entryExpiredDate": "1980-12-31T00:00:00"},
        {"reporterCode": 97, "reporterCodeIsoAlpha3": "EUR", "reporterDesc": "EU",
         "isGroup": True},
    ]}
    df = parse_comtrade_reporters(payload)
    assert df.filter(df["comtrade_code"] == 841)["is_current"].item() is False
    assert df.filter(df["comtrade_code"] == 97)["is_group"].item() is True
