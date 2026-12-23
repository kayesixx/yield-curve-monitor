import numpy as np
import pandas as pd
import pytest

from ycm import significance, site


def _quiet_then_wild():
    days = pd.bdate_range("2015-01-01", periods=2000)
    scale = np.where(np.arange(2000) < 1000, 1.0, 10.0)
    return pd.Series(np.random.default_rng(0).normal(0, scale), index=days)


def test_nearby_comparison_ignores_a_volatile_era():
    """Decisions bunched in a wild spell, but no wilder than the days around them."""
    moves = _quiet_then_wild()
    picked = moves.index[1100:1900:20]
    result = significance.compare_with_nearby(moves[picked], moves.drop(picked))
    assert result["pvalue"] > 0.05
    assert result["mean"] > moves.drop(picked).abs().mean()  # the naive comparison would be fooled


def test_nearby_comparison_finds_a_real_effect():
    moves = _quiet_then_wild()
    picked = moves.index[1100:1900:20]
    result = significance.compare_with_nearby(moves[picked] * 2, moves.drop(picked))
    assert result["pvalue"] < 0.01
    assert result["n"] == len(picked)


@pytest.mark.parametrize("p, expected", [(0.00001, "p < 0.001"), (0.0391, "p = 0.039"), (0.42, "p = 0.42")])
def test_p_text(p, expected):
    assert significance.p_text(p) == expected


def test_verdict_comes_before_the_collapsed_table():
    dates = pd.to_datetime(["2022-03-16", "2022-05-04"])
    results = pd.DataFrame({"date": dates, "move_bp": [25.0, 50.0]})
    for t in ("2y", "10y"):
        results[[f"{t}_change_bp", f"{t}_percentile", f"{t}_pvalue", f"{t}_n"]] = [[-3.0, 90.0, 0.1, 500]] * 2
    results.attrs["overall"] = {
        "2y": {"n": 2, "mean": 7.0, "ordinary_mean": 4.0, "pvalue": 0.001},
        "10y": {"n": 2, "mean": 6.0, "ordinary_mean": 4.5, "pvalue": 0.03},
    }
    html = site.decision_days_section(results, None)
    assert "Yes for the 2y" in html and "Weaker evidence for the 10y" in html
    assert "<b>fell</b> on 2 of 2 rises" in html
    assert html.index("Yes for the 2y") < html.index("<details>") < html.index("Policy move")
