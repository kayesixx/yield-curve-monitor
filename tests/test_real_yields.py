import pandas as pd
import pytest

from ycm import charts, cli, real_yields


def synthetic_yields():
    index = pd.date_range("2002-01-01", "2024-12-01", freq="MS")
    real = pd.Series(1.5, index=index)
    breakeven = pd.Series(2.0, index=index)
    real.loc["2024-12-01"] += 0.10
    breakeven.loc["2024-12-01"] += 0.02
    return pd.DataFrame({
        "nominal": real + breakeven + 0.02,
        "real": real,
        "breakeven": breakeven,
    })


def test_calculate_attributes_change_and_reconciles_yields():
    yields, summary = real_yields.calculate(synthetic_yields())

    assert yields.index.min() >= pd.Timestamp("2003-01-01")
    assert summary["nominal_chg_1m_bp"] == pytest.approx(12)
    assert summary["real_chg_1m_bp"] == pytest.approx(10)
    assert summary["breakeven_chg_1m_bp"] == pytest.approx(2)
    assert summary["driver_1m"] == "real yields"
    assert summary["nominal_chg_1y_bp"] == pytest.approx(12)
    assert summary["real_chg_1y_bp"] == pytest.approx(10)
    assert summary["breakeven_chg_1y_bp"] == pytest.approx(2)
    assert ((yields["nominal"] - yields["real"] - yields["breakeven"]).abs() * 100).max() <= 5


def test_real_command_prints_summary_and_creates_chart(tmp_path, monkeypatch, capsys):
    frame = synthetic_yields()
    monkeypatch.setattr(real_yields.data, "fetch_many", lambda *_args, **_kwargs: {
        series_id: frame[column]
        for column, series_id in real_yields.SERIES.items()
    })
    monkeypatch.setattr(cli, "PROJECT_DIR", tmp_path)
    monkeypatch.setattr(cli, "CHART_DIR", tmp_path / "docs")

    assert cli.main(["real", "--offline"]) == 0

    output = capsys.readouterr().out
    assert "10y at 3.64%: real 1.60% + breakeven 2.02%" in output
    assert "came mostly from real yields (+10bp)" in output
    assert (tmp_path / "docs" / "real_breakeven.png").is_file()


def test_real_breakeven_chart(tmp_path):
    path = charts.real_breakeven(synthetic_yields(), tmp_path / "real_breakeven.png")

    assert path.is_file()
