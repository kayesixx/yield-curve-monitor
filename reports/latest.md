# Yield curve monitor: latest findings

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
