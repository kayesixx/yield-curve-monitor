[![Tests](https://github.com/kayesixx/yield-curve-monitor/actions/workflows/tests.yml/badge.svg)](https://github.com/kayesixx/yield-curve-monitor/actions/workflows/tests.yml)

# US Yield Curve Monitor

This Python project tracks US Treasury yields and recession signals, tests the historical lead time of yield-curve inversions, and builds a daily-updated report and website. Its recession model is a 12-month-ahead probit based on the 10-year/3-month spread; the project also includes a UK gilt curve comparison and automated tests.

**[View the live site](https://kayesixx.github.io/yield-curve-monitor/)**

![US Treasury spread history](docs/spread_history.png)

## What it shows

- US Treasury curves and the 2s10s and 3m10y spreads, plus a near-term forward spread.
- Recent 1-week and 1-month 2s10s moves labelled as bull/bear steepeners or flatteners.
- The Kim–Wright 10-year term premium (`ycm term-premium`): how much of the 10-year yield is compensation for duration risk rather than expected short rates.
- Recession probabilities from a probit model, alongside in-sample and walk-forward validation.
- Historical inversion episodes and their lead times to NBER recessions.
- UK 10y–5y and 20y–10y gilt slopes.
- The gap between US and Japanese 10-year yields since the Bank of Japan began raising rates, and which side moved.
- How often the model's odds came true, by range.
- The past year's move in US and UK long yields, split into real yield and priced-in inflation, with US, UK and Japanese 10-year real yields side by side.
- Whether yields move more on Fed and Bank of England decision days than on ordinary days nearby.
- Charts and a plain-English summary, with the latest generated findings below and in [`reports/latest.md`](reports/latest.md).

## Method

Daily US constant-maturity yields and monthly model data come from FRED. The model uses the monthly 10-year yield minus the 3-month bill yield, converted to a comparable basis, to estimate the NBER recession indicator 12 months ahead. Validation refits the model using only outcomes available at each forecast date; the walk-forward score is out of sample. See [the methodology and series sources](docs/method.md) for equations, series identifiers, and validation details.

This is a small-sample, single-predictor model, not a causal explanation or investment forecast. NBER recession dates are assigned retrospectively, so the real-time-style evaluation does not reproduce the historical dates on which those labels became known.

## Latest findings

<details>
<summary>Expand current report</summary>

<!-- FINDINGS:START -->
_Data as of 22 December 2026. Regenerate with `ycm run`._

### Past month’s 2s10s move

**bear flattener**: 2y +22 bp, 10y +10 bp, 2s10s -12 bp.

### UK gilt curve moves

**UK gilts: past week — 5s10s (shortest available), bull steepener**: 5y -12 bp, 10y -5 bp, spread +7 bp.

**UK gilts: past month — 5s10s (shortest available), bull steepener**: 5y -27 bp, 10y -25 bp, spread +2 bp.

### Where the curve is now

| Spread | Level | 1w Δ | 1m Δ | 1y Δ | Regime | Percentile vs history |
|---|---|---|---|---|---|---|
| 2s10s | +17 bp | +0 | -12 | -49 | positive since Sep 2024 | 23rd |
| 3m10y | +57 bp | +12 | -3 | +7 | positive since Oct 2025 | 25th |
| ntfs | +54 bp | +26 | +8 | +74 | positive since Mar 2026 | 33rd |

**Recession probability (12 months ahead):** 12% for November 2027 (real-time probit on the 3m10y spread). This cycle's peak was 73% in May 2023.

### Track record of inversions

**2s10s** (daily data since 1976): 7 of 8 inversion episodes were followed by a recession within 36 months, calling 5 separate recessions; median warning 18 months (range 5–34). Missed: Mar 2020.

| Inverted from | to | Inverted days | Deepest | Recession began | Lead (months) | Outcome |
|---|---|---|---|---|---|---|
| Aug 1978 | May 1980 | 423 | -241 bp | Feb 1980 | 18 | recession |
| Sep 1980 | Jul 1982 | 400 | -170 bp | Aug 1981 | 11 | recession |
| Dec 1988 | Nov 1989 | 174 | -45 bp | Aug 1990 | 20 | recession |
| Mar 1990 | Mar 1990 | 16 | -14 bp | Aug 1990 | 5 | recession |
| May 1998 | Jul 1998 | 27 | -7 bp | Apr 2001 | 34 | recession |
| Feb 2000 | Dec 2000 | 227 | -52 bp | Apr 2001 | 14 | recession |
| Dec 2005 | Jun 2007 | 238 | -19 bp | Jan 2008 | 24 | recession |
| Jul 2022 | Sep 2024 | 539 | -108 bp | – | – | no recession |

**3m10y** (daily data since 1981): 5 of 6 inversion episodes were followed by a recession within 36 months, calling 4 separate recessions; median warning 11 months (range 1–18). No recession missed.

| Inverted from | to | Inverted days | Deepest | Recession began | Lead (months) | Outcome |
|---|---|---|---|---|---|---|
| Mar 1989 | Dec 1989 | 99 | -35 bp | Aug 1990 | 16 | recession |
| Jul 2000 | Feb 2001 | 134 | -95 bp | Apr 2001 | 9 | recession |
| Jul 2006 | Aug 2007 | 234 | -64 bp | Jan 2008 | 18 | recession |
| Mar 2019 | Oct 2019 | 104 | -52 bp | Mar 2020 | 11 | recession |
| Jan 2020 | Mar 2020 | 13 | -20 bp | Mar 2020 | 1 | recession |
| Oct 2022 | Oct 2025 | 621 | -189 bp | – | – | no recession |

**ntfs** (daily data since 1981): 6 of 8 inversion episodes were followed by a recession within 36 months, calling 4 separate recessions; median warning 16 months (range 8–31). No recession missed.

| Inverted from | to | Inverted days | Deepest | Recession began | Lead (months) | Outcome |
|---|---|---|---|---|---|---|
| May 1989 | Dec 1989 | 91 | -75 bp | Aug 1990 | 14 | recession |
| Nov 1995 | Feb 1996 | 34 | -25 bp | – | – | no recession |
| Aug 1998 | Dec 1998 | 55 | -42 bp | Apr 2001 | 31 | recession |
| Aug 2000 | Mar 2001 | 150 | -130 bp | Apr 2001 | 8 | recession |
| Jan 2006 | Mar 2006 | 15 | -16 bp | Jan 2008 | 24 | recession |
| Jul 2006 | Mar 2008 | 364 | -109 bp | Jan 2008 | 18 | recession |
| Dec 2018 | Sep 2020 | 223 | -89 bp | Mar 2020 | 14 | recession |
| Oct 2022 | Mar 2026 | 807 | -256 bp | – | – | no recession |

### Recession model

Probit: P(recession in t+12) = Φ(-0.75 -0.57 × spread), spread in percentage points; slope t-stat -10.0 (overstated: neighbouring months are nearly the same observation), McFadden pseudo-R² 0.20, n = 872 months. Ranking skill (AUC): 0.83 in-sample, 0.79 walk-forward out of sample, and 0.79 real-time since 1985 (0.5 = coin flip, 1 = perfect).

Peak real-time probability in the 2 years before each recession:

| Recession began | Peak probability | Crossed 30%? |
|---|---|---|
| Aug 1990 | 32% | yes |
| Apr 2001 | 46% | yes |
| Jan 2008 | 42% | yes |
| Mar 2020 | 39% | yes |
<!-- FINDINGS:END -->

</details>

## Charts

| | |
|---|---|
| ![Lead times](docs/lead_times.png) | ![Curve snapshots](docs/curve_snapshots.png) |

![Recession probability](docs/recession_probability.png)

## How it updates

The optional systemd user timer runs Tuesday through Saturday at 21:30 UK time, after US trading data is typically posted. It refreshes the data, checks alerts, rebuilds charts and reports, and publishes changed outputs. Downloads use a local cache (up to 12 hours by default) and fall back to cached data if a source is unavailable. `ycm check` fails when the latest daily curve observation is more than four US business days old; alert rules also flag data more than seven calendar days old.

## Run it locally

Requires Python 3.10 or later.

```bash
python -m venv .venv
.venv/bin/pip install -e ".[dev]"

.venv/bin/ycm status
.venv/bin/ycm episodes
.venv/bin/ycm run
.venv/bin/ycm status --offline  # use cached data only
.venv/bin/pytest                # tests use synthetic data; no network required
.venv/bin/ycm fed-days        # Treasury moves around Fed decisions
.venv/bin/ycm boe-days        # gilt moves around Bank Rate decisions
.venv/bin/ycm boe-windows     # how much of those moves was the announcement itself
.venv/bin/ycm split           # long yields split into real yield and priced-in inflation (US, UK)
.venv/bin/ycm term-premium    # Kim–Wright 10y term premium now
```

Install the systemd user timer with `deploy/install-timer.sh` if you want scheduled runs; it is not required for local use.
