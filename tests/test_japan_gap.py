import pandas as pd
import pytest

from ycm import charts, japan_gap, site


def series(values: dict) -> pd.Series:
    return pd.Series(list(values.values()), index=pd.to_datetime(list(values)), dtype=float)


US = series({"2024-03-15": 4.2, "2024-03-18": 4.3, "2024-03-19": 4.4, "2024-08-01": 4.0, "2024-08-05": 4.1})
JAPAN = series({"2024-03-18": 0.8, "2024-03-19": 0.7, "2024-08-01": 1.0, "2024-08-02": 9.9, "2024-08-05": 1.2})


def test_only_days_with_both_markets_are_compared():
    levels = japan_gap.gap(US, JAPAN)
    assert list(levels.index.strftime("%Y-%m-%d")) == ["2024-03-18", "2024-03-19", "2024-08-01", "2024-08-05"]
    assert levels["gap"].tolist() == pytest.approx([3.5, 3.7, 3.0, 2.9])


def test_change_starts_the_day_before_the_first_rise_and_adds_up():
    s = japan_gap.since_first_rise(japan_gap.gap(US, JAPAN))
    assert s["from"] == pd.Timestamp("2024-03-18")
    assert (s["us"], s["japan"], s["gap"]) == pytest.approx((-20, 40, -60))
    assert s["gap"] == pytest.approx(s["us"] - s["japan"])


def test_finding_counts_rises_and_names_each_side():
    text = japan_gap.finding(japan_gap.gap(US, JAPAN))
    assert "18 March 2024" in text and "5 August 2024, after 2 rises" in text
    assert "3.50 points" in text and "2.90 points" in text
    assert "Japan's yield rose 40bp and the US yield fell 20bp" in text


def test_nothing_is_claimed_without_data_before_the_first_rise():
    levels = japan_gap.gap(US.loc["2024-03-19":], JAPAN)
    assert japan_gap.finding(levels) == "" and japan_gap.section(levels) == ""
    assert japan_gap.finding(japan_gap.gap(US.iloc[:0], JAPAN)) == ""


def test_rises_are_in_order_and_go_up():
    assert list(japan_gap.BOJ_RISES) == sorted(japan_gap.BOJ_RISES)
    assert list(japan_gap.BOJ_RISES.values()) == sorted(japan_gap.BOJ_RISES.values())


def test_chart_is_drawn(tmp_path):
    levels = japan_gap.gap(US, JAPAN)
    assert charts.us_japan_gap(levels, japan_gap.rises_in(levels), tmp_path / "gap.png").is_file()


def test_japan_section_survives_when_the_gap_cannot_be_worked_out():
    assert site._gap_with_us(pd.DataFrame({"2y": [1.0]}), pd.DataFrame({"10y": [1.0]})) == ""
