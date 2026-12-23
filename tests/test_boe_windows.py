"""Made-up numbers throughout: no real UKMPD row may be committed."""

import os
from io import BytesIO

import numpy as np
import pandas as pd
import pytest

from ycm import boe_days, boe_windows, cli, preview, site


def made_up_windows(rows):
    return pd.DataFrame(rows, columns=["Datetime", "isMPC", "GB5YT=RR", "GB10YT=RR"]).assign(
        Datetime=lambda d: pd.to_datetime(d["Datetime"]))


def as_xlsx(windows) -> bytes:
    buffer = BytesIO()
    windows.to_excel(buffer, sheet_name="surprises", index=False)
    return buffer.getvalue()


@pytest.fixture
def windows():
    return made_up_windows([
        ("2020-03-10 12:00", True, 0.01, 0.02),    # announcement
        ("2020-03-10 12:30", False, 0.03, -0.01),  # its press conference
        ("2020-03-12 12:00", True, -0.05, None),   # no 10-year window
        ("2020-03-14 12:00", True, 0.02, 0.02),    # a Saturday: no gilt observation
        ("2020-03-17 12:00", True, 0.04, 0.03),
        ("2020-03-18 12:30", False, 0.09, 0.09),   # press conference with no announcement
    ])


@pytest.fixture
def gilts():
    days = pd.bdate_range("2020-03-09", "2020-03-18")
    return pd.DataFrame({"5y": [1.00, 1.06, 1.06, 1.02, 1.02, 1.02, 1.05, 1.05],
                         "10y": [2.00, 2.03, 2.03, 2.03, 2.03, 2.03, 2.10, 2.10]}, index=days)


def test_same_day_windows_are_summed_in_basis_points(windows, gilts):
    row = boe_windows.split_days(windows, gilts, start="2015-08-01").loc["2020-03-10"]
    assert row["5y_window_bp"] == pytest.approx(4)   # 0.01 + 0.03 percentage points
    assert row["5y_day_bp"] == pytest.approx(6)
    assert row["5y_other_bp"] == pytest.approx(2)
    assert row["10y_window_bp"] == pytest.approx(1)  # 0.02 - 0.01
    assert row["10y_other_bp"] == pytest.approx(2)


def test_days_without_a_window_or_a_gilt_observation_are_dropped(windows, gilts):
    days = boe_windows.split_days(windows, gilts)
    assert list(days.index.strftime("%Y-%m-%d")) == ["2020-03-10", "2020-03-17"]
    assert boe_windows.split_days(windows, gilts, start="2020-03-15").index[0] == pd.Timestamp("2020-03-17")


def made_up_days(n=40, seed=3):
    rng = np.random.default_rng(seed)
    frame = {}
    for tenor in ("5y", "10y"):
        window, other = rng.normal(0, 4, n), rng.normal(0, 4, n)
        frame.update({f"{tenor}_window_bp": window, f"{tenor}_other_bp": other, f"{tenor}_day_bp": window + other})
    return pd.DataFrame(frame, index=pd.bdate_range("2020-01-01", periods=n))


def test_r_squared_matches_a_regression_and_sits_inside_its_range():
    days = made_up_days()
    x, y = days["5y_window_bp"], days["5y_day_bp"]
    slope, intercept = np.polyfit(x, y, 1)
    by_hand = 1 - ((y - slope * x - intercept) ** 2).sum() / ((y - y.mean()) ** 2).sum()
    stats = boe_windows.explain(days, draws=300)["5y"]
    assert stats["r2"] == pytest.approx(by_hand)
    assert stats["low"] < stats["r2"] < stats["high"]
    assert stats["day"] == pytest.approx(y.abs().mean())


def test_download_is_cached_and_a_failure_uses_the_saved_copy(monkeypatch, tmp_path, windows):
    path = tmp_path / "ukmpd.xlsx"
    monkeypatch.setattr(boe_windows, "CACHE", path)
    monkeypatch.setattr(preview, "_get", lambda *a, **k: as_xlsx(windows))
    assert len(boe_windows.load()) == 6 and path.exists()
    saved = path.read_bytes()

    def down(*a, **k):
        raise OSError("down")
    monkeypatch.setattr(preview, "_get", down)
    os.utime(path, (0, 0))
    assert len(boe_windows.load()) == 6                      # stale, download fails, saved copy used
    monkeypatch.setattr(preview, "_get", lambda *a, **k: b"<html>error</html>")
    assert len(boe_windows.load()) == 6 and path.read_bytes() == saved  # an error page never replaces it


def test_no_copy_and_no_download_is_a_clear_error(monkeypatch, tmp_path):
    monkeypatch.setattr(boe_windows, "CACHE", tmp_path / "none.xlsx")
    with pytest.raises(FileNotFoundError):
        boe_windows.load(offline=True)
    with pytest.raises(RuntimeError, match="UKMPD"):
        boe_windows.load()


def test_file_that_ends_before_the_latest_decision_says_so(windows):
    assert boe_windows.ends_early(windows, today="2020-03-20") is None
    assert boe_windows.ends_early(windows, today="2020-05-08") == pd.Timestamp("2020-03-18")


def test_page_shows_averages_only_and_survives_missing_data():
    days = made_up_days()
    html = site.decision_days_section(None, None, (days, pd.Timestamp("2020-02-20")))
    assert "Was it the announcement" in html and "40 decision days" in html
    assert "ends on 20 February 2020" in html and "Journal of Monetary Economics" in html
    assert not any(f"{d:%Y-%m-%d}" in html for d in days.index)
    assert "Was it the announcement" not in site.decision_days_section(None, None)
    assert "Was it the announcement" not in site.decision_days_section(None, None, (days.head(5), None))


def test_command_prints_the_split(monkeypatch, capsys, windows, gilts):
    monkeypatch.setattr(boe_days, "load", lambda offline=False: (None, gilts))
    monkeypatch.setattr(boe_windows, "load", lambda **k: windows)
    monkeypatch.setattr(boe_windows, "explain", lambda days: {
        t: {"r2": .5, "low": .1, "high": .9, "window": 1, "day": 2} for t in ("5y", "10y")})
    assert cli.main(["boe-windows"]) == 0
    text = capsys.readouterr().out
    assert "2020-03-17" in text and "n = 2" in text
