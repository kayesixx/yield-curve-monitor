# Method and data sources

This page describes the calculations implemented by [`ycm/data.py`](../ycm/data.py), [`ycm/analysis.py`](../ycm/analysis.py), and [`ycm/preview.py`](../ycm/preview.py). The US recession model uses monthly FRED data; the UK preview and gilt chart are separate descriptive outputs.

## US yield curves and spreads

The daily curve contains constant-maturity Treasury yields, quoted in percent:

| Tenor | FRED series |
|---|---|
| 1 month | `DGS1MO` |
| 3 months | `DGS3MO` |
| 6 months | `DGS6MO` |
| 1 year | `DGS1` |
| 2 years | `DGS2` |
| 3 years | `DGS3` |
| 5 years | `DGS5` |
| 7 years | `DGS7` |
| 10 years | `DGS10` |
| 20 years | `DGS20` |
| 30 years | `DGS30` |

All are published by the [Federal Reserve Bank of St. Louis FRED database](https://fred.stlouisfed.org/). The daily spreads are calculated in basis points (bp):

```text
2s10s_t  = 100 × (10-year yield_t − 2-year yield_t)
3m10y_t  = 100 × (10-year yield_t − 3-month yield_t)
```

The near-term forward spread compares an estimated forward 3-month rate starting 18 months ahead with today's 3-month yield. The 18- and 21-month constant-maturity yields are linearly interpolated from the 1- and 2-year yields:

```text
y18_t       = y1y_t + 0.5 × (y2y_t − y1y_t)
y21_t       = y1y_t + 0.75 × (y2y_t − y1y_t)
forward_t   = (1.75 × y21_t − 1.5 × y18_t) / 0.25
NTFS_t      = 100 × (forward_t − y3m_t)
```

Here, yields are in percentage points and the output is in basis points. This is the project's interpolation-based estimate, not a directly observed forward rate.

## Recession probit

The monthly model series are:

| Model variable | FRED series | Description |
|---|---|---|
| `GS10` | `GS10` | Monthly 10-year Treasury yield, percent |
| `TB3MS` | `TB3MS` | Monthly 3-month Treasury bill rate, discount basis, percent |
| `USREC` | `USREC` | NBER recession indicator (1 during recession, 0 otherwise) |

These are also from [FRED](https://fred.stlouisfed.org/); `USREC` represents recession dates determined by the [National Bureau of Economic Research](https://www.nber.org/research/business-cycle-dating).

Before calculating the model spread, the 3-month bill's discount yield is converted to a bond-equivalent yield. For discount yield `r` in percent and a 91-day bill, let `d = r / 100`:

```text
bill_BEY = 100 × (365 × d) / (360 − 91 × d)
spread_t = GS10_t − bill_BEY_t
```

The probit uses the monthly spread to estimate the recession indicator 12 months later:

```text
P(USREC at t+12 = 1 | spread_t) = Φ(α + β × spread_t)
```

`Φ` is the standard normal cumulative distribution function. The coefficients `α` and `β` are fitted by maximum likelihood. The reported t-statistic treats every month as independent; spreads and recessions both persist from month to month, so it overstates the certainty. This is a one-variable statistical association; it does not explain causes or forecast the timing of a recession.

## Validation

The implementation reports three probability series:

- **In-sample:** fit once on the available history and score on those same observations. This describes fit, not out-of-sample forecast performance.
- **Monthly real-time-style:** refit for each month using only recession outcomes that would have matured by then, then predict 12 months ahead.
- **Annual-block walk-forward:** start in 1985, fit using matured outcomes, and forecast the next annual block before refitting. At least 240 training months and both outcome classes are required for a fit.

Performance is summarized with area under the ROC curve (AUC), where 0.5 is chance ranking and 1.0 is perfect ranking. The walk-forward forecasts are out of sample. The real-time-style series prevents training on future outcomes, but it uses the final FRED `USREC` history—not historical publication vintages—so it cannot reproduce when recession dates were first announced.

## UK series

The UK release preview does not feed the US recession model. Each item and source identifier used by the preview is listed here.

| Series | Source and identifier |
|---|---|
| CPI headline | [ONS](https://www.ons.gov.uk/economy/inflationandpriceindices/timeseries/d7g7/mm23/data), `d7g7` (`mm23`) |
| CPI core | [ONS](https://www.ons.gov.uk/economy/inflationandpriceindices/timeseries/dko8/mm23/data), `dko8` (`mm23`) |
| CPI services | [ONS](https://www.ons.gov.uk/economy/inflationandpriceindices/timeseries/d7nn/mm23/data), `d7nn` (`mm23`) |
| CPI food | [ONS](https://www.ons.gov.uk/economy/inflationandpriceindices/timeseries/d7g8/mm23/data), `d7g8` (`mm23`) |
| Pay growth, total and regular | [ONS](https://www.ons.gov.uk/employmentandlabourmarket/peopleinwork/earningsandworkinghours), `kac3` and `kai9` (`lms`). Both are shown; only regular pay counts in the tally, because total pay includes it |
| Unemployment rate | [ONS](https://www.ons.gov.uk/employmentandlabourmarket/peoplenotinwork/unemployment), `mgsx` (`lms`) |
| Bank Rate | [Bank of England database](https://www.bankofengland.co.uk/boeapps/database/), `IUDBEDR` |
| Gilt yields, 5y / 10y / 20y | [Bank of England database](https://www.bankofengland.co.uk/boeapps/database/), `IUDSNZC` / `IUDMNZC` / `IUDLNZC` |
| GBP/USD and Brent crude | [Yahoo Finance chart data](https://query1.finance.yahoo.com/), `GBPUSD=X` and `BZ=F` |

The gilt chart uses daily zero-coupon yields from 2000 onward to calculate:

```text
UK 10y−5y slope_t  = 100 × (10-year gilt yield_t − 5-year gilt yield_t)
UK 20y−10y slope_t = 100 × (20-year gilt yield_t − 10-year gilt yield_t)
```

These values are in basis points. The chart compares the two UK slopes with the US 3m10y Treasury spread; it is not part of the probit model.

## Central-bank decision days

For each decision, the move is the close on the day minus the previous close. The test compares the average absolute move with ordinary days up to 60 trading days either side of each decision, because decisions bunch in volatile spells and a whole-history comparison would overstate the effect. The p-value is the share of 10,000 draws, each picking one nearby ordinary day per decision, whose average is at least as large.

The Fed list contains rate changes only, so its other meetings count as ordinary days; the same is true of Bank of England holds before 2020. Closing yields also reflect any other news that day.

### The announcement or other news?

[`ycm/boe_windows.py`](../ycm/boe_windows.py) (`ycm boe-windows`) splits each Bank of England decision day since August 2015 in two:

```text
window_t = 100 × (move around the announcement + move around the press conference, if there was one)
day_t    = 100 × (fitted yield_t − fitted yield on the previous observed day)
other_t  = day_t − window_t
```

The window moves are the `GB5YT=RR` and `GB10YT=RR` columns of the UK Monetary Policy Event-Study Database: Braun, Miranda-Agrippino and Saha, "Measuring Monetary Policy in the UK: the UK Monetary Policy Event-Study Database", Journal of Monetary Economics (2024), [Bank of England](https://www.bankofengland.co.uk/working-paper/2023/measuring-monetary-policy-in-the-uk-ukmpd). Daily yields are the Bank's `IUDSNZC` (5-year) and `IUDMNZC` (10-year). The share explained is the R² of `day` on `window`, with a 95% range from 2,000 resamples of whole decision days.

- The window uses a traded benchmark bond and the daily figure a fitted zero-coupon yield, so part of "other" is just that difference.
- Days without a window or a gilt observation are dropped. Nothing is filled in.
- The file is downloaded at most once a week and kept out of the repository, because licensed market data sits underneath. The site shows averages only. If a download fails, the last saved copy is used, and the page says when the latest decision isn't covered.

## Real yield or inflation?

[`ycm/yield_split.py`](../ycm/yield_split.py) (`ycm split`) splits a change in a long yield between two dates:

```text
nominal change = 100 × (nominal_end − nominal_start)
real change    = 100 × (real_end − real_start)
priced-in inflation change = nominal change − real change
```

Each date uses the last day, on or before it, when both yields exist, and the dates used are shown. The page shows the past year; `ycm split --start 2025-12-31 --end 2026-08-17` does any two dates.

| Country | Nominal | Real |
|---|---|---|
| US, 10 and 30 years | FRED `DGS10`, `DGS30` | FRED `DFII10`, `DFII30` |
| UK, 5, 10 and 30 years | [Bank of England](https://www.bankofengland.co.uk/statistics/yield-curves) nominal spot curve | Bank of England real spot curve |
| Japan, 10 years (level only) | Ministry of Finance daily yield on the auction day | Yield at the lowest accepted price, latest 10-year inflation-indexed auction |

The Bank's current-month file is read every day. Its archive, about 65 MB, is downloaded only when the saved history has a gap.

Priced-in inflation is not a pure forecast: it includes a premium for inflation risk and a discount because inflation-linked bonds are harder to trade. UK bonds are linked to RPI, which has run above CPI, so UK and US real yields can't be compared directly. US yields are par yields and UK yields are zero-coupon yields. Japan's auction yield is a simple yield.

## Data handling and limitations

FRED series are fetched as CSV and cached locally. By default a cache younger than 12 hours is reused; when a refresh fails, an available cache is used instead. The daily curve freshness check is based on US business days. UK sources are fetched independently, so unavailable UK data does not prevent the US charts and site from being built.

The recession record contains relatively few cycles, and the probit has only one predictor. NBER recession dates are retrospective, while yields and other economic relationships may change over time. Inversion episodes and model probabilities are historical indicators, not certainty about what happens next.
