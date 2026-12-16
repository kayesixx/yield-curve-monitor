import numpy as np
import pandas as pd

from ycm.analysis import walk_forward


def synthetic_monthly():
    idx = pd.date_range("1960-01-01", "2010-12-01", freq="MS")
    rng = np.random.default_rng(42)
    gs10 = pd.Series(5 + rng.normal(0, 1, len(idx)), index=idx)
    tb3ms = pd.Series(4.0, index=idx)
    usrec = pd.Series(0, index=idx)
    usrec[(gs10.shift(12) < 4.5) & (idx.year >= 1965)] = 1
    return pd.DataFrame({"gs10": gs10, "tb3ms": tb3ms, "usrec": usrec})


def test_walk_forward_predictions_are_annual_and_start_at_requested_date():
    monthly = synthetic_monthly()
    prob = walk_forward(monthly, start="1985-01-01")

    assert prob.loc[:"1984-12-01"].isna().all()
    assert prob.loc["1985-01-01":"1985-12-01"].notna().all()
    assert prob.loc["1986-01-01":"1986-12-01"].notna().all()
    assert prob.dropna().between(0, 1).all()


def test_walk_forward_predictions_do_not_use_data_after_cutoff():
    monthly = synthetic_monthly()
    changed = monthly.copy()
    cutoff = pd.Timestamp("1995-12-01")
    changed.loc[changed.index > cutoff, "gs10"] += 20
    changed.loc[changed.index > cutoff, "usrec"] = 1 - changed.loc[
        changed.index > cutoff, "usrec"
    ]

    original_prob = walk_forward(monthly, start="1985-01-01")
    changed_prob = walk_forward(changed, start="1985-01-01")

    pd.testing.assert_series_equal(
        original_prob.loc[:"1995-12-01"],
        changed_prob.loc[:"1995-12-01"],
    )
