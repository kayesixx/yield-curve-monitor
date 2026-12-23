import pandas as pd
import pytest

from ycm.analysis import curve_regime


@pytest.mark.parametrize(
    ("short_change", "long_change", "label"),
    [
        (-0.20, -0.05, "bull steepener"),
        (0.05, 0.20, "bear steepener"),
        (-0.05, -0.20, "bull flattener"),
        (0.20, 0.05, "bear flattener"),
    ],
)
def test_curve_regime_classifies_all_four_moves(short_change, long_change, label):
    curve = pd.DataFrame({"2y": [4.0, 4.0 + short_change],
                          "10y": [4.0, 4.0 + long_change]})

    move = curve_regime(curve, days=1)

    assert move == {
        "label": label,
        "d_short_bp": pytest.approx(short_change * 100),
        "d_long_bp": pytest.approx(long_change * 100),
        "d_spread_bp": pytest.approx((long_change - short_change) * 100),
        "days": 1,
    }


def test_curve_regime_little_changed():
    curve = pd.DataFrame({"2y": [4.0, 3.99], "10y": [4.0, 4.0]})

    move = curve_regime(curve, days=1)

    assert move["label"] == "little changed"
    assert move["d_spread_bp"] == pytest.approx(1.0)


@pytest.mark.parametrize(
    ("short_change", "long_change", "label"),
    [
        (0.14, 0.15, "parallel shift up"),
        (-0.15, -0.14, "parallel shift down"),
        (0.01, 0.02, "little changed"),
        (0.01, -0.005, "little changed"),
    ],
)
def test_curve_regime_names_a_parallel_shift(short_change, long_change, label):
    curve = pd.DataFrame({"2y": [4.0, 4.0 + short_change],
                          "10y": [4.0, 4.0 + long_change]})

    assert curve_regime(curve, days=1)["label"] == label


def test_curve_regime_spread_move_of_exactly_the_threshold_is_not_parallel():
    curve = pd.DataFrame({"2y": [4.72, 4.86], "10y": [4.86, 5.02]})

    assert curve_regime(curve, days=1)["label"] == "bear steepener"


def test_curve_regime_returns_none_without_enough_data():
    curve = pd.DataFrame({"2y": [4.0, 3.9], "10y": [4.5, 4.4]})

    assert curve_regime(curve, days=2) is None
