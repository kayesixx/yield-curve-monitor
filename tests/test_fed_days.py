import pandas as pd
import pytest

from ycm import cli, significance
from ycm.fed_days import calculate_fed_days, markdown_report


def test_fed_decisions_use_announcement_day_close_and_prior_close():
    target_upper = pd.Series(
        [5.0, 4.75],
        index=pd.to_datetime(["2024-09-18", "2024-09-19"]),
    )
    yields = pd.DataFrame(
        {"2y": [4.0, 4.2, 4.25], "10y": [4.5, 4.6, 4.65]},
        index=pd.to_datetime([
            "2024-09-17", "2024-09-18", "2024-09-19",
        ]),
    )

    result = calculate_fed_days(target_upper, yields).set_index("date")

    announcement = result.loc[pd.Timestamp("2024-09-18")]
    assert announcement["effective_date"] == pd.Timestamp("2024-09-19")
    assert announcement["move_bp"] == -25
    assert announcement["before_date"] == pd.Timestamp("2024-09-17")
    assert announcement["after_date"] == pd.Timestamp("2024-09-18")
    assert announcement["2y_change_bp"] == pytest.approx(20)
    assert announcement["10y_change_bp"] == pytest.approx(10)
    assert announcement["2s10s_change_bp"] == pytest.approx(-10)


def test_weekend_announcement_uses_friday_and_monday_closes():
    target_upper = pd.Series(
        [0.25, 0.0],
        index=pd.to_datetime(["2020-03-13", "2020-03-16"]),
    )
    yields = pd.DataFrame(
        {"2y": [0.5, 0.25], "10y": [0.8, 0.6]},
        index=pd.to_datetime(["2020-03-13", "2020-03-16"]),
    )

    result = calculate_fed_days(target_upper, yields).iloc[0]

    assert result["date"] == pd.Timestamp("2020-03-15")
    assert result["effective_date"] == pd.Timestamp("2020-03-16")
    assert result["before_date"] == pd.Timestamp("2020-03-13")
    assert result["after_date"] == pd.Timestamp("2020-03-16")
    assert result["2y_change_bp"] == pytest.approx(-25)
    assert result["10y_change_bp"] == pytest.approx(-20)
    assert result["2s10s_change_bp"] == pytest.approx(5)


def test_markdown_report_includes_summary_line():
    target_upper = pd.Series(
        [5.25, 5.5, 5.5],
        index=pd.to_datetime(["2024-01-03", "2024-01-04", "2024-01-05"]),
    )
    yields = pd.DataFrame(
        {"2y": [4.0, 4.1, 4.2], "10y": [4.5, 4.55, 4.6]},
        index=pd.to_datetime(["2024-01-02", "2024-01-03", "2024-01-04"]),
    )

    report = markdown_report(calculate_fed_days(target_upper, yields))

    assert "| 2024-01-03 | 2024-01-04 | +25.0 | 2024-01-02 | 2024-01-03 | +10.0 |" in report
    assert "2y percentile" in report
    assert "10y p-value" in report
    assert "10,000 resamples of ordinary business-day moves" in report
    assert "Window is announcement-day close versus the prior close" in report
    assert "Average yield moves — hikes: 2y +10.0 bp, 2s10s -5.0 bp; cuts: no decisions." in report


def test_fed_days_cli_writes_markdown(tmp_path, monkeypatch, capsys):
    target_upper = pd.Series(
        [5.25, 5.5, 5.5],
        index=pd.to_datetime(["2024-01-03", "2024-01-04", "2024-01-05"]),
    )
    yields = pd.DataFrame(
        {"2y": [4.0, 4.1, 4.2], "10y": [4.5, 4.55, 4.6]},
        index=pd.to_datetime(["2024-01-02", "2024-01-03", "2024-01-04"]),
    )
    results = calculate_fed_days(target_upper, yields)
    monkeypatch.setattr(cli, "PROJECT_DIR", tmp_path)
    monkeypatch.setattr(cli.fed_days, "fetch_fed_days", lambda **_: results)

    assert cli.main(["fed-days", "--offline"]) == 0

    output = tmp_path / "docs" / "fed_days.md"
    stdout = capsys.readouterr().out
    assert "2024-01-03" in output.read_text(encoding="utf-8")
    assert "2y_pvalue" in stdout
    assert "report: docs/fed_days.md" in stdout


def test_same_day_fred_changes_keep_the_true_announcement_date():
    days = pd.bdate_range("2015-12-10", "2015-12-22")
    target = pd.Series(0.25, index=days)
    target.loc["2015-12-16":] = 0.50
    yields = pd.DataFrame({"2y": range(len(days)), "10y": range(len(days))}, index=days, dtype=float)
    result = calculate_fed_days(target, yields).iloc[0]
    assert result["date"] == pd.Timestamp("2015-12-16")
    assert result["effective_date"] == pd.Timestamp("2015-12-17")
    assert result["before_date"] == pd.Timestamp("2015-12-15")


def test_ordinary_days_start_at_the_first_decision():
    days = pd.bdate_range("2020-01-01", periods=40)
    yields = pd.DataFrame({"2y": [float(i) for i in range(40)]}, index=days)
    events = pd.DataFrame({"after_date": [days[20], days[30]], "2y_change_bp": [100.0, 100.0]})
    out = significance.add_ordinary_day_significance(events, yields, ("2y",), draws=50)
    assert out["2y_n"].tolist() == [18, 18]  # days 20-39 minus the two decisions
