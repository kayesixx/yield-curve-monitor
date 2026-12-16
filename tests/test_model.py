import numpy as np
import pandas as pd
import pytest

from ycm import analysis


def test_fit_probit_recovers_synthetic_relationship():
    rng = np.random.default_rng(42)
    x = rng.normal(1, 1.5, 20000)
    y = (rng.normal(size=x.size) < -0.8 - 0.6 * x).astype(float)

    fit = analysis.fit_probit(x, y)

    assert fit.alpha == pytest.approx(-0.8, abs=0.05)
    assert fit.beta == pytest.approx(-0.6, abs=0.05)


def test_auc_perfect_and_random_scores():
    assert analysis.auc([0.1, 0.2, 0.8, 0.9], [0, 0, 1, 1]) == 1.0

    rng = np.random.default_rng(7)
    labels = np.repeat([0, 1], 1000)
    scores = rng.random(labels.size)
    assert analysis.auc(scores, labels) == pytest.approx(0.5, abs=0.03)


def test_recession_model_probabilities_on_small_monthly_frame():
    rng = np.random.default_rng(12)
    index = pd.date_range("2000-01-01", periods=96, freq="MS")
    monthly = pd.DataFrame({
        "gs10": rng.normal(4.5, 0.8, len(index)),
        "tb3ms": rng.normal(3.0, 0.5, len(index)),
        "usrec": (rng.random(len(index)) < 0.2).astype(float),
    }, index=index)

    model = analysis.recession_model(
        monthly, horizon=3, realtime_from="2004-01-01", min_train=24,
    )

    assert model.data["prob_insample"].between(0, 1).all()
    realtime = model.data["prob_realtime"].dropna()
    assert not realtime.empty
    assert realtime.between(0, 1).all()


def test_inversion_episodes_and_hit_rate():
    index = pd.bdate_range("2000-01-03", periods=400)
    spread = pd.Series([10] * 20 + [-10] * 15 + [10] * 365, index=index)
    recession_index = pd.date_range("1999-01-01", "2003-12-01", freq="MS")
    recessions = pd.Series(0, index=recession_index)
    recessions.loc["2001-02-01"] = 1

    episodes = analysis.inversion_episodes(
        spread, recessions, as_of=pd.Timestamp("2003-01-01"),
    )
    summary = analysis.hit_rate(episodes)

    assert len(episodes) == 1
    assert episodes[0].outcome == "recession"
    assert summary == {
        "episodes": 1,
        "judged": 1,
        "followed_by_recession": 1,
        "recessions_called": 1,
        "false_signals": 0,
        "median_lead_months": episodes[0].lead_months,
        "min_lead_months": episodes[0].lead_months,
        "max_lead_months": episodes[0].lead_months,
    }
