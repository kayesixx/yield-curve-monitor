"""Inversion episodes, recession lead times, and a probit recession model."""

from __future__ import annotations

from dataclasses import dataclass, asdict

import numpy as np
import pandas as pd
from scipy.optimize import minimize
from scipy.stats import norm

AVG_MONTH_DAYS = 30.4375


# --------------------------------------------------------------------------
# Recessions
# --------------------------------------------------------------------------

def recession_periods(usrec: pd.Series) -> list[tuple[pd.Timestamp, pd.Timestamp]]:
    """(first month, last month) of each NBER recession in a 0/1 monthly series.

    FRED's USREC marks the months *after* the NBER peak through the trough, so
    the first flagged month is the first month of contraction.
    """
    rec = usrec.dropna().astype(int)
    prev = rec.shift(1, fill_value=0)
    nxt = rec.shift(-1, fill_value=0)
    starts = rec.index[(rec == 1) & (prev == 0)]
    ends = rec.index[(rec == 1) & (nxt == 0)]
    return list(zip(starts, ends))


# --------------------------------------------------------------------------
# Inversion episodes
# --------------------------------------------------------------------------

@dataclass
class Episode:
    spread: str
    start: pd.Timestamp
    end: pd.Timestamp
    inverted_days: int          # trading days with spread < 0 inside the episode
    deepest_bp: float
    deepest_date: pd.Timestamp
    recession_start: pd.Timestamp | None
    lead_months: float | None   # episode start -> recession start
    outcome: str                # "recession", "no recession", "too early to tell"

    def as_row(self) -> dict:
        d = asdict(self)
        for k in ("start", "end", "deepest_date", "recession_start"):
            if d[k] is not None:
                d[k] = d[k].date()
        return d


def inversion_runs(spread: pd.Series) -> list[tuple[int, int]]:
    """(first, last) integer positions of each unbroken run of negative values."""
    neg = (spread.to_numpy() < 0).astype(np.int8)
    edges = np.diff(np.concatenate([[0], neg, [0]]))
    starts = np.flatnonzero(edges == 1)
    ends = np.flatnonzero(edges == -1) - 1
    return list(zip(starts.tolist(), ends.tolist()))


def inversion_episodes(
    spread: pd.Series,
    usrec: pd.Series,
    name: str = "",
    min_days: int = 10,
    merge_gap: int = 60,
    horizon_months: int = 36,
    as_of: pd.Timestamp | None = None,
) -> list[Episode]:
    """Group daily inversions into episodes and match each to the next recession.

    * Runs separated by fewer than ``merge_gap`` positive trading days are one
      episode (the curve flickering around zero is one signal, not ten).
    * Episodes with fewer than ``min_days`` inverted days are noise and dropped.
    * A recession "follows" an episode if it starts after the episode starts
      and within ``horizon_months``. If that window has not fully passed yet and
      no recession has come, the outcome is "too early to tell".
    """
    spread = spread.dropna()
    if spread.empty:
        return []
    as_of = as_of or spread.index[-1]
    runs = inversion_runs(spread)

    merged: list[list[int]] = []
    for s, e in runs:
        if merged and s - merged[-1][1] - 1 < merge_gap:
            merged[-1][1] = e
        else:
            merged.append([s, e])

    rec_starts = [s for s, _ in recession_periods(usrec)]
    episodes = []
    for s, e in merged:
        window = spread.iloc[s : e + 1]
        n_inv = int((window < 0).sum())
        if n_inv < min_days:
            continue
        if s == 0:
            # Already inverted when the data begins: the true start is unknown,
            # so neither a lead time nor a hit/miss can be measured.
            continue
        start, end = spread.index[s], spread.index[e]
        horizon_end = start + pd.DateOffset(months=horizon_months)
        # Recession months are dated to the 1st, so "strictly after the inversion
        # began" also rules out a recession already starting that month.
        nxt = next((r for r in rec_starts if start < r <= horizon_end), None)
        if nxt is not None:
            lead = max((nxt - start).days, 0) / AVG_MONTH_DAYS
            outcome = "recession"
        else:
            lead = None
            outcome = "too early to tell" if horizon_end > as_of else "no recession"
        episodes.append(Episode(
            spread=name, start=start, end=end, inverted_days=n_inv,
            deepest_bp=round(float(window.min()), 1), deepest_date=window.idxmin(),
            recession_start=nxt, lead_months=None if lead is None else round(lead, 1),
            outcome=outcome,
        ))
    return episodes


def episodes_frame(episodes: list[Episode]) -> pd.DataFrame:
    return pd.DataFrame([e.as_row() for e in episodes])


def hit_rate(episodes: list[Episode]) -> dict:
    judged = [e for e in episodes if e.outcome != "too early to tell"]
    hits = [e for e in judged if e.outcome == "recession"]
    leads = [e.lead_months for e in hits]
    return {
        "episodes": len(episodes),
        "judged": len(judged),
        "followed_by_recession": len(hits),
        "recessions_called": len({e.recession_start for e in hits}),
        "false_signals": len(judged) - len(hits),
        "median_lead_months": float(np.median(leads)) if leads else None,
        "min_lead_months": float(min(leads)) if leads else None,
        "max_lead_months": float(max(leads)) if leads else None,
    }


def missed_recessions(episodes: list[Episode], usrec: pd.Series, since: pd.Timestamp) -> list[pd.Timestamp]:
    """Recessions after ``since`` that no inversion episode flagged in advance."""
    flagged = {e.recession_start for e in episodes if e.recession_start is not None}
    return [s for s, _ in recession_periods(usrec) if s >= since and s not in flagged]


def calibration(model: "RecessionModel", usrec: pd.Series, since: str = "1985",
                bands: tuple[float, ...] = (0.0, 0.15, 0.30, 1.0)) -> list[dict]:
    """How often a recession was under way ``horizon`` months after each range of real-time odds.

    Months whose outcome is not known yet are left out.
    """
    outcome = usrec.dropna().shift(-model.horizon)
    both = pd.DataFrame({"p": model.data["prob_realtime"], "y": outcome}).dropna().loc[since:]
    rows = []
    for low, high in zip(bands, bands[1:]):
        inside = both[(both["p"] >= low) & ((both["p"] < high) | (high == bands[-1]))]
        rows.append({"low": low, "high": high, "months": len(inside),
                     "share": float(inside["y"].mean()) if len(inside) else None})
    return rows


# --------------------------------------------------------------------------
# Current state
# --------------------------------------------------------------------------

def curve_regime(curve: pd.DataFrame, days: int, short: str = "2y", long: str = "10y",
                 min_bp: float = 2.0) -> dict | None:
    """Classify a recent yield-curve move as a bull/bear steepener/flattener.

    When the spread barely moves but both yields rise or fall by ``min_bp`` or more, it is a
    parallel shift: "little changed" would hide the move in yields.
    """
    if days < 1:
        raise ValueError("days must be positive")
    observations = curve[[short, long]].dropna()
    if len(observations) <= days:
        return None

    latest = observations.iloc[-1]
    previous = observations.iloc[-1 - days]
    d_short = float((latest[short] - previous[short]) * 100)
    d_long = float((latest[long] - previous[long]) * 100)
    d_spread = float(((latest[long] - latest[short]) -
                      (previous[long] - previous[short])) * 100)
    # Round first, so floating-point noise can't decide a borderline case.
    if round(abs(d_spread), 1) < min_bp:
        if round(min(d_short, d_long), 1) >= min_bp:
            label = "parallel shift up"
        elif round(max(d_short, d_long), 1) <= -min_bp:
            label = "parallel shift down"
        else:
            label = "little changed"
    else:
        direction = "steepener" if d_spread > 0 else "flattener"
        cycle = "bull" if (d_short + d_long) / 2 < 0 else "bear"
        label = f"{cycle} {direction}"

    return {
        "label": label,
        "d_short_bp": round(d_short, 1),
        "d_long_bp": round(d_long, 1),
        "d_spread_bp": round(d_spread, 1),
        "days": days,
    }


def current_state(spread: pd.Series) -> dict:
    """Latest level, recent changes, regime, and where today sits in history."""
    s = spread.dropna()
    last = float(s.iloc[-1])

    def change(n: int) -> float | None:
        return round(last - float(s.iloc[-1 - n]), 1) if len(s) > n else None

    inverted = last < 0
    flipped = np.flatnonzero((s.to_numpy() < 0) != inverted)
    since = s.index[flipped[-1] + 1] if flipped.size else s.index[0]
    return {
        "date": s.index[-1].date(),
        "bp": round(last, 1),
        "inverted": inverted,
        "chg_1w_bp": change(5),
        "chg_1m_bp": change(21),
        "chg_1y_bp": change(252),
        "regime_since": since.date(),
        "regime_trading_days": int(len(s) - (flipped[-1] + 1 if flipped.size else 0)),
        "percentile": round(float((s < last).mean() * 100), 1),
    }


# --------------------------------------------------------------------------
# Probit recession model (in the style of Estrella & Mishkin / NY Fed)
# --------------------------------------------------------------------------

def bill_bond_equivalent(discount_pct: pd.Series, days: int = 91) -> pd.Series:
    """Convert a T-bill discount yield to a bond-equivalent yield (both in %).

    The 10-year yield is quoted bond-equivalent, the 3-month bill on a discount
    basis; the NY Fed converts the bill before taking the spread, so we do too.
    """
    d = discount_pct / 100
    return 100 * 365 * d / (360 - days * d)


@dataclass
class ProbitFit:
    alpha: float
    beta: float
    se_alpha: float
    se_beta: float
    loglik: float
    pseudo_r2: float
    n: int

    def prob(self, spread_pp):
        return norm.cdf(self.alpha + self.beta * np.asarray(spread_pp, dtype=float))


def fit_probit(x: np.ndarray, y: np.ndarray) -> ProbitFit:
    """Maximum-likelihood probit of y (0/1) on a constant and x."""
    x = np.asarray(x, dtype=float)
    y = np.asarray(y, dtype=float)
    X = np.column_stack([np.ones_like(x), x])

    def nll(b):
        z = X @ b
        return -np.sum(y * norm.logcdf(z) + (1 - y) * norm.logcdf(-z))

    def grad(b):
        z = X @ b
        # d/dz log Phi(z) = phi/Phi ; d/dz log Phi(-z) = -phi/Phi(-z)
        lam1 = np.exp(norm.logpdf(z) - norm.logcdf(z))
        lam0 = np.exp(norm.logpdf(z) - norm.logcdf(-z))
        return -(X.T @ (y * lam1 - (1 - y) * lam0))

    res = minimize(nll, x0=np.zeros(2), jac=grad, method="BFGS")
    b = res.x
    # Standard errors from the analytic Hessian of the probit log-likelihood
    z = X @ b
    lam1 = np.exp(norm.logpdf(z) - norm.logcdf(z))
    lam0 = np.exp(norm.logpdf(z) - norm.logcdf(-z))
    w = y * lam1 * (lam1 + z) + (1 - y) * lam0 * (lam0 - z)
    H = X.T @ (X * w[:, None])
    se = np.sqrt(np.diag(np.linalg.inv(H)))
    p0 = y.mean()
    ll_null = len(y) * (p0 * np.log(p0) + (1 - p0) * np.log(1 - p0))
    ll = -res.fun
    return ProbitFit(float(b[0]), float(b[1]), float(se[0]), float(se[1]),
                     float(ll), float(1 - ll / ll_null), len(y))


def auc(score: np.ndarray, y: np.ndarray) -> float:
    """Area under the ROC curve (probability a recession month outranks a calm one)."""
    score = np.asarray(score, dtype=float)
    y = np.asarray(y, dtype=bool)
    ranks = pd.Series(score).rank().to_numpy()
    n1, n0 = y.sum(), (~y).sum()
    return float((ranks[y].sum() - n1 * (n1 + 1) / 2) / (n1 * n0))


def walk_forward(monthly: pd.DataFrame, horizon: int = 12,
                 start: str = "1985-01-01", step_months: int = 12) -> pd.Series:
    """Predict recession probabilities in annual blocks using only matured outcomes."""
    if horizon < 1 or step_months < 1:
        raise ValueError("horizon and step_months must be positive")
    m = monthly.dropna(subset=["gs10", "tb3ms"]).copy()
    m["spread_pp"] = m["gs10"] - bill_bond_equivalent(m["tb3ms"])
    m["target"] = m["usrec"].shift(-horizon)
    prob = pd.Series(np.nan, index=monthly.index, dtype=float)
    cutoff = pd.Timestamp(start)
    last = m.index.max()
    while cutoff <= last:
        known_by = cutoff - pd.DateOffset(months=horizon)
        known = m.loc[m.index <= known_by].dropna(subset=["spread_pp", "target"])
        if len(known) >= 240 and known["target"].nunique() == 2:
            fit = fit_probit(known["spread_pp"], known["target"])
            next_cutoff = cutoff + pd.DateOffset(months=step_months)
            forecast = m.loc[(m.index >= cutoff) & (m.index < next_cutoff)]
            forecast = forecast.dropna(subset=["spread_pp"])
            prob.loc[forecast.index] = fit.prob(forecast["spread_pp"])
        cutoff += pd.DateOffset(months=step_months)
    return prob


@dataclass
class RecessionModel:
    fit: ProbitFit
    data: pd.DataFrame      # spread_pp, target, prob_insample, prob_realtime
    horizon: int
    auc_insample: float
    auc_realtime: float
    auc_walk_forward: float
    realtime_from: pd.Timestamp


def recession_model(monthly: pd.DataFrame, horizon: int = 12,
                    realtime_from: str = "1985-01-01", min_train: int = 240) -> RecessionModel:
    """P(US in recession ``horizon`` months from now | today's 3m10y spread).

    Two versions:
      * in-sample: one probit fitted on all history (best fit, but it has seen
        the future it is "predicting");
      * real-time: for each month, refit using only outcomes known by then, and
        predict forward. This is what you could actually have known.
    """
    m = monthly.dropna(subset=["gs10", "tb3ms"]).copy()
    m["spread_pp"] = m["gs10"] - bill_bond_equivalent(m["tb3ms"])
    m["target"] = m["usrec"].shift(-horizon)
    train = m.dropna(subset=["target", "spread_pp"])
    fit = fit_probit(train["spread_pp"], train["target"])
    m["prob_insample"] = fit.prob(m["spread_pp"])

    rt = pd.Series(np.nan, index=m.index)
    start = pd.Timestamp(realtime_from)
    for i, t in enumerate(m.index):
        if t < start:
            continue
        # At month t we only know recession status up to t, so targets up to t - horizon.
        known = m.iloc[: max(i - horizon + 1, 0)].dropna(subset=["target"])
        if len(known) < min_train or known["target"].nunique() < 2:
            continue
        f = fit_probit(known["spread_pp"], known["target"])
        rt.iloc[i] = f.prob([m["spread_pp"].iloc[i]])[0]
    m["prob_realtime"] = rt
    m["prob_walk_forward"] = walk_forward(monthly, horizon=horizon)

    scored_in = m.dropna(subset=["target"])
    scored_rt = m.dropna(subset=["target", "prob_realtime"])
    scored_wf = m.dropna(subset=["target", "prob_walk_forward"])
    return RecessionModel(
        fit=fit,
        data=m[["spread_pp", "target", "prob_insample", "prob_realtime", "prob_walk_forward"]],
        horizon=horizon,
        auc_insample=auc(scored_in["prob_insample"], scored_in["target"]),
        auc_realtime=auc(scored_rt["prob_realtime"], scored_rt["target"]),
        auc_walk_forward=auc(scored_wf["prob_walk_forward"], scored_wf["target"]),
        realtime_from=start,
    )
