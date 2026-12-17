import pandas as pd
import pytest

from ycm import cli
from ycm.fed_days import calculate_fed_days, markdown_report


def test_fed_decisions_use_previous_and_next_yield_observations():
    target_upper = pd.Series(
        [5.25, 5.5, 5.5, 5.25],
        index=pd.to_datetime(["2024-01-04", "2024-01-05", "2024-01-08", "2024-01-09"]),
    )
    yields = pd.DataFrame(
        {"2y": [4.0, 4.1, 4.2, 4.0, 3.9], "10y": [4.5, 4.55, 4.6, 4.5, 4.4]},
        index=pd.to_datetime([
            "2024-01-04", "2024-01-05", "2024-01-08", "2024-01-09", "2024-01-10",
        ]),
    )

    result = calculate_fed_days(target_upper, yields).set_index("date")

    friday = result.loc[pd.Timestamp("2024-01-05")]
    assert friday["move_bp"] == 25
    assert friday["before_date"] == pd.Timestamp("2024-01-04")
    assert friday["after_date"] == pd.Timestamp("2024-01-08")
    assert friday["2y_change_bp"] == pytest.approx(20)
    assert friday["10y_change_bp"] == pytest.approx(10)
    assert friday["2s10s_change_bp"] == pytest.approx(-10)

    tuesday = result.loc[pd.Timestamp("2024-01-09")]
    assert tuesday["move_bp"] == -25
    assert tuesday["before_date"] == pd.Timestamp("2024-01-08")
    assert tuesday["after_date"] == pd.Timestamp("2024-01-10")
    assert tuesday["2y_change_bp"] == pytest.approx(-30)
    assert tuesday["10y_change_bp"] == pytest.approx(-20)
    assert tuesday["2s10s_change_bp"] == pytest.approx(10)


def test_markdown_report_includes_summary_line():
    target_upper = pd.Series(
        [5.25, 5.5, 5.5],
        index=pd.to_datetime(["2024-01-04", "2024-01-05", "2024-01-08"]),
    )
    yields = pd.DataFrame(
        {"2y": [4.0, 4.1, 4.2], "10y": [4.5, 4.55, 4.6]},
        index=pd.to_datetime(["2024-01-04", "2024-01-05", "2024-01-08"]),
    )

    report = markdown_report(calculate_fed_days(target_upper, yields))

    assert "| 2024-01-05 | +25.0 | 2024-01-04 | 2024-01-08 | +20.0 | +10.0 | -10.0 |" in report
    assert "Average yield moves — hikes: 2y +20.0 bp, 2s10s -10.0 bp; cuts: no decisions." in report


def test_fed_days_cli_writes_markdown(tmp_path, monkeypatch, capsys):
    target_upper = pd.Series(
        [5.25, 5.5, 5.5],
        index=pd.to_datetime(["2024-01-04", "2024-01-05", "2024-01-08"]),
    )
    yields = pd.DataFrame(
        {"2y": [4.0, 4.1, 4.2], "10y": [4.5, 4.55, 4.6]},
        index=pd.to_datetime(["2024-01-04", "2024-01-05", "2024-01-08"]),
    )
    results = calculate_fed_days(target_upper, yields)
    monkeypatch.setattr(cli, "PROJECT_DIR", tmp_path)
    monkeypatch.setattr(cli.fed_days, "fetch_fed_days", lambda **_: results)

    assert cli.main(["fed-days", "--offline"]) == 0

    output = tmp_path / "docs" / "fed_days.md"
    assert "2024-01-05" in output.read_text(encoding="utf-8")
    assert "report: docs/fed_days.md" in capsys.readouterr().out
