import polars as pl

from esf.etl.faostat import normalize_csv

CSV = '''Area Code,Area Code (M49),Area,Item Code,Item Code (CPC),Item,Element Code,Element,Year Code,Year,Unit,Value,Flag,Note
"107","'384","Cote d'Ivoire","661","'01640","Cocoa beans","5510","Production","2022","2022","t","2200000.0","A",
"107","'384","Cote d'Ivoire","661","'01640","Cocoa beans","5312","Area harvested","2022","2022","ha","4000000.0","A",
"107","'384","Cote d'Ivoire","661","'01640","Cocoa beans","5111","Stocks","2022","2022","An","1.0","A",
"107","'384","Cote d'Ivoire","661","'01640","Cocoa beans","5510","Production","1990","1990","t","800000.0","A",
'''


def test_normalize_filters_elements_and_years(tmp_path):
    path = tmp_path / "qcl.csv"
    path.write_text(CSV)
    df = normalize_csv(path, "QCL", first_year=2000).collect()
    assert set(df["element"]) == {"Production", "Area harvested"}
    assert df["year"].min() == 2022
    row = df.filter(pl.col("element") == "Production").row(0, named=True)
    assert row["m49_code"] == 384 and row["item_cpc"] == "01640" and row["value"] == 2.2e6
