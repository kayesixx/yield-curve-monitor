import numpy as np
import pandas as pd

from ycm import cli, charts, term_premium


def test_calculate_expectations_and_discards_pre_1990_observations():
    index = pd.to_datetime(["1989-12-29", "1990-01-02", "1990-01-03"])
    premium = pd.Series([1.0, 0.5, 0.75], index=index)
    zero_coupon_yield = pd.Series([8.0, 4.0, 4.5], index=index)

    history = term_premium.calculate(premium, zero_coupon_yield)

    assert history.index.tolist() == list(index[1:])
    assert history["term_premium"].tolist() == [0.5, 0.75]
    assert history["expectations"].tolist() == [3.5, 3.75]
    assert (history["expectations"] + history["term_premium"]).tolist() == [4.0, 4.5]


def test_load_fetches_matching_kim_wright_series(monkeypatch):
    fetched = []
    index = pd.to_datetime(["1990-01-02"])

    def fetch(series_id, **_):
        fetched.append(series_id)
        value = 0.5 if series_id == "THREEFYTP10" else 4.0
        return pd.Series([value], index=index)

    monkeypatch.setattr(term_premium.data, "fetch", fetch)

    history = term_premium.load(offline=True)

    assert fetched == ["THREEFYTP10", "THREEFY10"]
    assert history["expectations"].iloc[0] + history["term_premium"].iloc[0] == 4.0


def test_summary_changes_and_percentile():
    index = pd.date_range("1990-01-01", periods=254, freq="B")
    history = pd.DataFrame({
        "term_premium": np.arange(254) / 100,
        "expectations": np.full(254, 3.0),
    }, index=index)

    result = term_premium.summary(history)

    assert result["term_premium"] == 2.53
    assert result["expectations"] == 3.0
    assert result["term_premium_1m_bp"] == 21.0
    assert result["term_premium_1y_bp"] == 252.0
    assert result["expectations_1m_bp"] == 0.0
    assert result["expectations_1y_bp"] == 0.0
    assert result["percentile"] == 99.6


def test_term_premium_cli_prints_one_line(monkeypatch, capsys):
    history = pd.DataFrame(
        {"term_premium": [0.5, 0.6], "expectations": [3.0, 3.1]},
        index=pd.to_datetime(["2024-01-02", "2024-01-03"]),
    )
    monkeypatch.setattr(term_premium, "load", lambda **_: history)

    assert cli.main(["term-premium", "--offline"]) == 0

    output = capsys.readouterr().out
    assert output.count("\n") == 1
    assert "10y term premium 0.60%" in output
    assert "expectations 3.10%" in output
    assert "term premium 1m n/a bp, 1y n/a bp" in output


def test_term_premium_chart_is_written(tmp_path):
    index = pd.date_range("1990-01-01", periods=3, freq="MS")
    history = pd.DataFrame({"term_premium": [-0.2, 0.1, 0.3]}, index=index)
    recessions = pd.Series([0, 1, 0], index=index)

    path = charts.term_premium(history, recessions, tmp_path / "term_premium.png")

    assert path.is_file()
