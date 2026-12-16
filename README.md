[![Tests](https://github.com/kayesixx/yield-curve-monitor/actions/workflows/tests.yml/badge.svg)](https://github.com/kayesixx/yield-curve-monitor/actions/workflows/tests.yml)

# US Yield Curve Monitor

This Python project tracks US Treasury yields and recession signals, tests the historical lead time of yield-curve inversions, and builds a daily-updated report and website. Its recession model is a 12-month-ahead probit based on the 10-year/3-month spread; the project also includes a UK gilt curve comparison and automated tests.

## What it shows

- US Treasury curves and the 2s10s and 3m10y spreads, plus a near-term forward spread.
- Recession probabilities from a probit model, alongside in-sample and walk-forward validation.
- Historical inversion episodes and their lead times to NBER recessions.
- UK 10y–5y and 20y–10y gilt slopes.
- Charts and a plain-English summary, with the latest generated findings in [`reports/latest.md`](reports/latest.md).

## Method

Daily US constant-maturity yields and monthly model data come from FRED. The model uses the monthly 10-year yield minus the 3-month bill yield, converted to a comparable basis, to estimate the NBER recession indicator 12 months ahead. Validation refits the model using only outcomes available at each forecast date; the walk-forward score is out of sample. See [the methodology and series sources](docs/method.md) for equations, series identifiers, and validation details.

This is a small-sample, single-predictor model, not a causal explanation or investment forecast. NBER recession dates are assigned retrospectively, so the real-time-style evaluation does not reproduce the historical dates on which those labels became known.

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
```

Install the systemd user timer with `deploy/install-timer.sh` if you want scheduled runs; it is not required for local use.

## Live site

[View the live monitor](https://kayesixx.github.io/yield-curve-monitor/).

<details>
<summary>Latest generated findings</summary>

<!-- FINDINGS:START -->
Run `ycm run` to refresh these findings. The current report is available at [`reports/latest.md`](reports/latest.md).
<!-- FINDINGS:END -->

</details>
