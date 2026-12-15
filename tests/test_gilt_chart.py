import pandas as pd

from ycm import charts, site


def test_gilt_slope_chart_and_uk_site_link(tmp_path):
    index = pd.to_datetime(["2000-01-03", "2000-01-04"])
    uk = pd.DataFrame({"10y-5y": [50, -10], "20y-10y": [20, 5]}, index=index)
    us = pd.DataFrame({"3m10y": [100, 80]}, index=index)
    path = charts.gilt_slope(uk, us, tmp_path / "gilt_slope.png")

    assert path.is_file()
    body, _ = site.uk_section({})
    assert 'src="gilt_slope.png"' in body
    assert "A negative gilt slope means longer-term yields are below shorter-term yields" in body
