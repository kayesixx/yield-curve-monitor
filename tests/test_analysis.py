import numpy as np
import pandas as pd
import pytest

from ycm.formatting import ordinal
from ycm import analysis as a, data, report


def bdays(start, values):
    idx = pd.bdate_range(start, periods=len(values))
    return pd.Series(values, index=idx, dtype=float)


def usrec(start, end, rec_months):
    idx = pd.date_range(start, end, freq="MS")
    s = pd.Series(0, index=idx)
    for m in rec_months:
        s.loc[pd.Timestamp(m)] = 1
    return s


def test_recession_periods():
    r = usrec("2000-01-01", "2001-12-01", ["2000-03-01", "2000-04-01", "2001-06-01"])
    assert a.recession_periods(r) == [
        (pd.Timestamp("2000-03-01"), pd.Timestamp("2000-04-01")),
        (pd.Timestamp("2001-06-01"), pd.Timestamp("2001-06-01")),
    ]


def test_runs():
    s = bdays("2020-01-01", [1, -1, -1, 2, -3, 4])
    assert a.inversion_runs(s) == [(1, 2), (4, 4)]


def test_episode_merge_filter_and_lead():
    # 20 positive, 15 inverted, 10 positive (short gap -> merged), 15 inverted, 300 positive
    vals = [50] * 20 + [-10] * 15 + [5] * 10 + [-30] * 15 + [40] * 300
    s = bdays("2000-01-03", vals)
    rec = usrec("1999-01-01", "2003-12-01", ["2001-02-01", "2001-03-01"])
    eps = a.inversion_episodes(s, rec, min_days=10, merge_gap=60, horizon_months=36)
    assert len(eps) == 1
    e = eps[0]
    assert e.inverted_days == 30
    assert e.deepest_bp == -30
    assert e.recession_start == pd.Timestamp("2001-02-01")
    assert e.outcome == "recession"
    assert e.lead_months == pytest.approx((pd.Timestamp("2001-02-01") - e.start).days / 30.4375, abs=0.1)


def test_short_blips_dropped_and_no_recession():
    vals = [20] * 5 + [-1] * 3 + [20] * 100 + [-5] * 12 + [20] * 900
    s = bdays("2010-01-04", vals)
    rec = usrec("2009-01-01", "2016-12-01", [])
    eps = a.inversion_episodes(s, rec, min_days=10)
    assert len(eps) == 1 and eps[0].inverted_days == 12
    assert eps[0].outcome == "no recession"


def test_too_early_to_tell():
    vals = [20] * 5 + [-5] * 30 + [10] * 20
    s = bdays("2024-01-01", vals)
    rec = usrec("2023-01-01", "2024-12-01", [])
    assert a.inversion_episodes(s, rec)[0].outcome == "too early to tell"


def test_recession_already_underway_not_counted():
    # Inversion starts mid-March 2001, recession began 1 March 2001: not a prediction.
    s = bdays("2001-03-15", [-5] * 20 + [10] * 900)
    s = pd.concat([bdays("2001-01-01", [10] * 40).loc[: "2001-03-14"], s])
    rec = usrec("2000-01-01", "2006-12-01", ["2001-03-01", "2001-04-01"])
    e = a.inversion_episodes(s, rec)[0]
    assert e.recession_start is None and e.outcome == "no recession"


def test_episode_at_data_start_is_dropped():
    s = bdays("2000-01-03", [-5] * 20 + [10] * 400)
    rec = usrec("1999-01-01", "2003-12-01", [])
    assert a.inversion_episodes(s, rec) == []


def test_current_state():
    s = bdays("2020-01-01", [10.0] * 300 + [-5.0] * 10)
    st = a.current_state(s)
    assert st["inverted"] and st["bp"] == -5
    assert st["regime_trading_days"] == 10
    assert st["chg_1w_bp"] == 0 and st["chg_1y_bp"] == -15


def test_bond_equivalent_conversion():
    # 5% discount on a 91-day bill -> about 5.13% bond-equivalent
    assert a.bill_bond_equivalent(pd.Series([5.0])).iloc[0] == pytest.approx(5.13, abs=0.01)


def test_cmt_interpolation_endpoints_and_ntfs_formula():
    assert data.interpolate_cmt(4.0, 3.6, 1) == pytest.approx(4.0)
    assert data.interpolate_cmt(4.0, 3.6, 2) == pytest.approx(3.6)

    idx = pd.date_range("2020-01-02", periods=1)
    curve = pd.DataFrame({"1y": [4.0], "2y": [3.6], "3m": [4.2],
                          "10y": [4.5]}, index=idx)
    # y(18m)=3.8%, y(21m)=3.7%; forward=3.1%, so NTFS=-110bp.
    assert data.spreads(curve)["ntfs"].iloc[0] == pytest.approx(-110.0)


def test_ordinal_percentile_suffix():
    assert [ordinal(round(v)) for v in (1, 2, 3, 4, 11, 12, 13, 21, 22)] == [
        "1st", "2nd", "3rd", "4th", "11th", "12th", "13th", "21st", "22nd"
    ]


def test_probit_recovers_parameters():
    rng = np.random.default_rng(0)
    x = rng.normal(1, 1.5, 20000)
    y = (rng.normal(size=x.size) < -0.8 - 0.6 * x).astype(float)
    f = a.fit_probit(x, y)
    assert f.alpha == pytest.approx(-0.8, abs=0.05)
    assert f.beta == pytest.approx(-0.6, abs=0.05)
    assert f.se_beta < 0.05 and 0 < f.pseudo_r2 < 1


def test_auc():
    assert a.auc(np.array([0.1, 0.2, 0.8, 0.9]), np.array([0, 0, 1, 1])) == 1.0
    assert a.auc(np.array([0.9, 0.8, 0.2, 0.1]), np.array([0, 0, 1, 1])) == 0.0
    assert a.auc(np.array([0.5, 0.5]), np.array([0, 1])) == 0.5


def test_recession_model_realtime_uses_no_future():
    # Spread perfectly predicts recessions 12 months later, but only from 2000.
    idx = pd.date_range("1960-01-01", "2010-12-01", freq="MS")
    rng = np.random.default_rng(1)
    gs10 = pd.Series(5 + rng.normal(0, 1, len(idx)), index=idx)
    tb3 = pd.Series(4.0, index=idx)
    rec = pd.Series(0, index=idx)
    rec[(gs10.shift(12) - 4 < 0) & (idx.year >= 1965)] = 1
    m = pd.DataFrame({"gs10": gs10, "tb3ms": tb3, "usrec": rec})
    model = a.recession_model(m, realtime_from="1990-01-01")
    assert model.data["prob_realtime"].loc[:"1989-12-01"].isna().all()
    assert model.data["prob_realtime"].loc["1990-01-01":].notna().all()
    assert model.fit.beta < 0
