[![Tests](https://github.com/kayesixx/yield-curve-monitor/actions/workflows/tests.yml/badge.svg)](https://github.com/kayesixx/yield-curve-monitor/actions/workflows/tests.yml)

# US Yield Curve Monitor

A Python tool that tracks the US Treasury yield curve every day and tests how well curve inversions have predicted US recessions since the 1970s.

It pulls free data from FRED (St. Louis Fed). It then finds every inversion of the **2s10s** (10-year minus 2-year) and **3m10y** (10-year minus 3-month) spreads, measures how many months each one came before the next NBER recession, and estimates a **probit recession model** the way the New York Fed does. A systemd timer runs it every evening and sends a desktop alert when the curve inverts, un-inverts or moves sharply, then commits the refreshed charts and findings back to this repo (`deploy/publish.sh`), including the website.

The site also labels recent 1-week and 1-month 2s10s moves as bull/bear steepeners or flatteners.

![Spread history](docs/spread_history.png)

## Findings

The block below is written by `ycm report` and refreshed by the daily run.

<!-- FINDINGS:START -->
_Data as of 15 December 2026. Regenerate with `ycm run`._

### Where the curve is now

| Spread | Level | 1w Δ | 1m Δ | 1y Δ | Regime | Percentile vs history |
|---|---|---|---|---|---|---|
| 2s10s | +17 bp | -1 | -10 | -45 | positive since Sep 2024 | 23rd |
| 3m10y | +45 bp | -19 | -38 | -3 | positive since Oct 2025 | 21st |
| ntfs | +28 bp | -33 | -57 | +47 | positive since Mar 2026 | 23rd |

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

Probit: P(recession in t+12) = Φ(-0.75 -0.57 × spread), spread in percentage points; slope t-stat -10.0, McFadden pseudo-R² 0.20, n = 872 months. Ranking skill (AUC): 0.83 in-sample, 0.79 walk-forward out of sample, and 0.79 real-time since 1985 (0.5 = coin flip, 1 = perfect).

Peak real-time probability in the 2 years before each recession:

| Recession began | Peak probability | Crossed 30%? |
|---|---|---|
| Aug 1990 | 32% | yes |
| Apr 2001 | 46% | yes |
| Jan 2008 | 42% | yes |
| Mar 2020 | 39% | yes |
<!-- FINDINGS:END -->

## Charts

| | |
|---|---|
| ![Lead times](docs/lead_times.png) | ![Curve snapshots](docs/curve_snapshots.png) |

![Recession probability](docs/recession_probability.png)

## What I took from it

- **Inversions have a strong record, but not a perfect one.** Every US recession from 1980 to 2008 was preceded by a 2s10s inversion, typically 1–2 years ahead. That gap is long and varies a lot, so an inversion says a recession is likely within two years, not when it will start.
- **The 2022–2025 inversion was the deepest and longest since the early 1980s, and no recession followed** within 36 months. Possible explanations include household and corporate balance sheets that had locked in low fixed rates during 2020–21, a large fiscal deficit, and a term premium pushed down by post-QE bond holdings. It is the best evidence that the signal can fail.
- **COVID shows the opposite problem.** The 3m10y inverted in 2019 and a recession began in March 2020, but the cause was a pandemic, not the credit cycle the curve reflects. A "hit" like that inflates the track record.
- **The 3m10y spread warns later but more consistently** than 2s10s: a median of about 11 months vs 18, and a 9–18 month range (excluding COVID) vs 5–34. The 3-month bill tracks the current policy rate almost exactly, which is one reason Fed research prefers this spread.
- **Recessions tend to start after the curve re-steepens.** In 1990, 2001, 2008 and 2020 both spreads were 60–120 bp above their lows when the recession began, because the Fed was already cutting rates. That is why the alerts treat *un-inverting* as just as important as inverting.

## How it works

| Step | Detail |
|---|---|
| Data | 11 daily constant-maturity yields (1m to 30y, `DGS*`), monthly `GS10` / `TB3MS`, and the NBER recession flag `USREC`, downloaded as CSV from FRED. Cached in `data/`, refreshed at most every 12 hours, with retries. If FRED is unreachable it falls back to the cache. |
| Episodes | A run of negative spread days. Runs less than 60 trading days apart are merged into one episode, and episodes with fewer than 10 inverted days are dropped as noise. An episode that was already inverted when the data begins is excluded, because its true start date is unknown. |
| Lead time | Months from the first inverted day to the first month of the next NBER recession that starts *after* the inversion began and within 36 months. If the 36-month window hasn't fully passed yet, the outcome is "too early to tell". |
| Probit model | P(recession in month t+12) = Φ(α + β × spread_t). The spread is the 10-year yield minus the 3-month bill, with the bill converted from discount basis to bond-equivalent yield as the NY Fed does. Fitted by maximum likelihood with analytic standard errors. |
| Real-time test | From 1985, the model is refitted each month using only outcomes known by that month, then used to predict 12 months ahead. This gives a fair out-of-sample track record next to the in-sample fit. Both are scored with AUC. |
| Alerts | Spread changes sign since the last run (inverted / un-inverted); a move of at least 15 bp in 5 trading days (adjustable); data more than 7 days old. Each alert is printed, written to `state/alerts.log` and shown as a desktop notification. |

## Usage

```bash
python -m venv .venv && .venv/bin/pip install -e ".[dev]"

.venv/bin/ycm status      # spreads now, recent changes, recession probability
.venv/bin/ycm episodes    # every inversion episode and what followed
.venv/bin/ycm run         # daily job: alerts + charts (docs/) + report (README, reports/latest.md)
.venv/bin/ycm check --move-bp 10   # alerts only, with a tighter threshold
.venv/bin/ycm status --offline     # cached data only

.venv/bin/pytest          # unit tests (synthetic data, no network)
deploy/install-timer.sh   # daily systemd user timer, Tue–Sat 21:30
```

## Website

The daily run also builds a plain-English website from the same data (`ycm site`, served by GitHub Pages from `docs/`): https://kayesixx.github.io/yield-curve-monitor/

## UK release preview

`ycm preview` is an on-demand checklist for forming a view before a UK data release. It pulls the latest CPI (headline, core, services, food), pay growth and unemployment from the ONS, Bank Rate and gilt yields from the Bank of England, and GBP/USD and Brent from Yahoo Finance. It lists the next release dates, then marks each recent move as upward or downward pressure on inflation.

It doesn't forecast. Prices only move on the surprise, so the point is to compare your read with consensus and write it down:

    ycm call cpi --consensus 3.6 --mine 3.7 --why "services sticky, pay still hot"
    ycm calls        # after the release: fills in the actual and scores the call

`ycm calls` keeps a running record of how often you were on the right side of consensus.

## Limitations

- **NBER dates recessions after the fact**, often 6–12 months later. The "real-time" model uses recession flags as they are known today, not as they were announced at the time, so its real-time record is a little better than what was truly achievable.
- **Few events.** Nine US recessions since 1960 means every hit rate here rests on a small sample. One more false signal or missed recession would change it noticeably.
- **One variable.** The probit uses only the term spread. Adding credit spreads, the near-term forward spread (Engstrom & Sharpe, 2018) or the term premium would probably help with cases like 2022–25.
- **Structural change.** QE, larger Fed balance sheets and changes in who owns Treasuries may have weakened the link between the curve and growth since 2008.

## Project layout

```
ycm/data.py       FRED download, caching, retries, curve & spread construction
ycm/analysis.py   episodes, lead times, current state, probit model, AUC
ycm/charts.py     the four charts in docs/
ycm/alerts.py     alert rules (pure function) + delivery (log, desktop)
ycm/report.py     Markdown findings, spliced into this README
ycm/cli.py        `ycm` command
tests/            18 unit tests
deploy/           systemd service + timer
```

Data: Board of Governors of the Federal Reserve System and NBER, via FRED, Federal Reserve Bank of St. Louis.
