"""Command line: ``ycm run`` does everything; the other commands do one step."""

from __future__ import annotations

import argparse
import logging
import sys

import pandas as pd

from . import alerts, analysis, charts, data, report
from .data import PROJECT_DIR

CHART_DIR = PROJECT_DIR / "docs"


def _load(args):
    kw = {"offline": args.offline, "max_age_hours": 0 if args.refresh else 12}
    curve = data.daily_curve(**kw)
    monthly = data.monthly(**kw)
    return curve, data.spreads(curve), monthly


def _episodes(spreads, monthly):
    return {n: analysis.inversion_episodes(spreads[n], monthly["usrec"], name=n)
            for n in spreads.columns}


def cmd_status(args) -> int:
    _, spreads, monthly = _load(args)
    for n in spreads.columns:
        st = analysis.current_state(spreads[n])
        flag = "INVERTED" if st["inverted"] else "positive"
        print(f"{n:>6}: {st['bp']:+6.0f} bp  ({flag} since {st['regime_since']})  "
              f"1w {st['chg_1w_bp']:+.0f}  1m {st['chg_1m_bp']:+.0f}  1y {st['chg_1y_bp']:+.0f}  "
              f"[{st['date']}]")
    model = analysis.recession_model(monthly)
    rt = model.data["prob_realtime"].dropna()
    print(f"recession probability, {model.horizon}m ahead: {rt.iloc[-1]:.0%}")
    return 0


def cmd_episodes(args) -> int:
    _, spreads, monthly = _load(args)
    with pd.option_context("display.width", 160):
        for n, eps in _episodes(spreads, monthly).items():
            print(f"\n== {n} ==")
            print(analysis.episodes_frame(eps).drop(columns="spread").to_string(index=False))
            print(analysis.hit_rate(eps))
    return 0


def cmd_charts(args, loaded=None) -> int:
    curve, spreads, monthly = loaded or _load(args)
    CHART_DIR.mkdir(exist_ok=True)
    usrec = monthly["usrec"]
    paths = [
        charts.spread_history(spreads, usrec, CHART_DIR / "spread_history.png"),
        charts.curve_snapshots(curve, spreads, CHART_DIR / "curve_snapshots.png"),
        charts.recession_probability(analysis.recession_model(monthly), usrec,
                                     CHART_DIR / "recession_probability.png"),
        charts.lead_times(_episodes(spreads, monthly), CHART_DIR / "lead_times.png"),
    ]
    for p in paths:
        print(f"chart: {p.relative_to(PROJECT_DIR)}")
    return 0


def cmd_report(args, loaded=None) -> int:
    _, spreads, monthly = loaded or _load(args)
    text = report.findings(spreads, _episodes(spreads, monthly),
                           analysis.recession_model(monthly), monthly["usrec"])
    out = report.write(text)
    print(f"report: {out.relative_to(PROJECT_DIR)} (README findings updated)")
    return 0


def cmd_check(args, loaded=None) -> int:
    _, spreads, _ = loaded or _load(args)
    state = alerts.load_state()
    found, new_state = alerts.evaluate(spreads, state, move_bp=args.move_bp)
    alerts.deliver(found, desktop=not args.no_notify)
    alerts.save_state(new_state)
    if not state:
        print("first run: baseline saved (inversion alerts compare against it from the next run)")
    elif not found:
        print("no alerts")
    return 0


def cmd_run(args) -> int:
    loaded = _load(args)
    cmd_check(args, loaded)
    cmd_charts(args, loaded)
    cmd_report(args, loaded)
    return 0


def main(argv=None) -> int:
    common = argparse.ArgumentParser(add_help=False)
    common.add_argument("--offline", action="store_true", help="use cached data only")
    common.add_argument("--refresh", action="store_true", help="ignore the cache and re-download")
    common.add_argument("-v", "--verbose", action="store_true")
    p = argparse.ArgumentParser(prog="ycm", description="US Treasury yield-curve monitor")
    sub = p.add_subparsers(dest="cmd", required=True)
    sub.add_parser("status", parents=[common], help="current spreads and recession probability")
    sub.add_parser("episodes", parents=[common], help="every inversion episode and what followed")
    sub.add_parser("charts", parents=[common], help="regenerate PNG charts in docs/")
    sub.add_parser("report", parents=[common], help="write reports/latest.md and update README findings")
    for name in ("check", "run"):
        sp = sub.add_parser(name, parents=[common], help="evaluate alert rules" if name == "check"
                            else "check alerts, then charts and report (the daily job)")
        sp.add_argument("--move-bp", type=float, default=15,
                        help="alert when a spread moves this many bp in 5 trading days (default 15)")
        sp.add_argument("--no-notify", action="store_true", help="no desktop notification")
    args = p.parse_args(argv)
    logging.basicConfig(level=logging.INFO if args.verbose else logging.WARNING,
                        format="%(levelname)s %(message)s")
    handler = {"status": cmd_status, "episodes": cmd_episodes, "charts": cmd_charts,
               "report": cmd_report, "check": cmd_check, "run": cmd_run}[args.cmd]
    return handler(args)


if __name__ == "__main__":
    sys.exit(main())
