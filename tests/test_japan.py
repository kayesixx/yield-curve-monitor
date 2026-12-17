import logging
from pathlib import Path

import pandas as pd
import pytest

from ycm import charts, japan, site
from ycm.japan import _download


FIXTURE = Path(__file__).parent / "fixtures" / "japan_jgb.csv"


def test_parse_jgb_csv_skips_metadata_and_keeps_blank_yields():
    raw = FIXTURE.read_bytes()
    assert "基準日".encode("cp932") in raw
    curve = japan.parse_jgb_csv(raw)

    assert list(curve.columns) == ["2y", "10y", "30y"]
    assert curve.loc["2000-01-03"].to_dict() == {"2y": 1.6, "10y": 2.5, "30y": 3.2}
    assert curve.loc["2000-01-04", "2y"] == pytest.approx(1.65)
    assert pd.isna(curve.loc["2000-01-04", "10y"])
    assert curve.loc["2000-01-04", "30y"] == pytest.approx(3.15)
    assert len(curve) == 2


def test_parse_japanese_era_dates_and_headers():
    curve = japan.parse_jgb_csv(
        "Date,2Y,10Y,30Y\nR2.1.6,0.1,0.2,0.3\n"
    )
    assert curve.index[0] == pd.Timestamp("2020-01-06")
    assert japan.parse_jgb_csv("Date,2Y,10Y,30Y\n1974/9/24,0.1,0.2,0.3\n").index[0] == pd.Timestamp("1974-09-24")


def test_daily_curve_uses_cached_data_offline(tmp_path, monkeypatch):
    cache = tmp_path / "japan_jgb.csv"
    fixture_curve = japan.parse_jgb_csv(FIXTURE.read_bytes())
    fixture_curve.to_csv(cache)
    monkeypatch.setattr(japan, "JGB_CACHE", cache)
    monkeypatch.setattr(japan, "_download", lambda _: (_ for _ in ()).throw(AssertionError("network used")))

    curve = japan.daily_curve(offline=True)

    pd.testing.assert_frame_equal(curve, fixture_curve)


def test_daily_curve_falls_back_to_cache_and_warns(tmp_path, monkeypatch, caplog):
    cache = tmp_path / "japan_jgb.csv"
    fixture_curve = japan.parse_jgb_csv(FIXTURE.read_bytes())
    fixture_curve.to_csv(cache)
    cache.touch()
    monkeypatch.setattr(japan, "JGB_CACHE", cache)
    monkeypatch.setattr(japan, "_download", lambda _: (_ for _ in ()).throw(OSError("HTTP 404")))

    with caplog.at_level(logging.WARNING, logger="ycm.japan"):
        curve = japan.daily_curve(max_age_hours=0)

    pd.testing.assert_frame_equal(curve, fixture_curve)
    assert "Using cached Japan JGB data after MOF download failure" in caplog.text


def test_download_sends_browser_user_agent(monkeypatch):
    captured = {}

    def open_request(request, timeout):
        captured["user_agent"] = request.get_header("User-agent")
        captured["timeout"] = timeout

        class Response:
            def __enter__(self):
                return self

            def __exit__(self, *_):
                return None

            def read(self):
                return b"csv"

        return Response()

    monkeypatch.setattr(japan.urllib.request, "urlopen", open_request)

    assert _download(japan.JGB_URL) == b"csv"
    assert captured["user_agent"].startswith("Mozilla/5.0")
    assert captured["timeout"] == 60


def test_japan_slope_finding_and_chart(tmp_path):
    index = pd.to_datetime(["2000-01-03", "2000-01-04", "2000-01-05"])
    curve = pd.DataFrame({"2y": [1.0, 1.0, 1.0], "10y": [1.9, 1.5, 2.0],
                          "30y": [2.5, 2.6, 2.7]}, index=index)

    body, finding = site.japan_section(curve)
    chart = charts.japan_curve(curve, tmp_path / "japan_curve.png")

    assert "current 10y-2y JGB slope is <b>+100bp</b>" in finding
    assert "67th percentile" in finding
    assert 'id="japan"' in body
    assert chart.is_file()
