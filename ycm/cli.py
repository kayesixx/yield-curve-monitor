"""Command line: ``ycm run`` does everything; the other commands do one step."""

from __future__ import annotations

import argparse
import logging
import sys

import pandas as pd

from . import alerts, analysis, boe_days, boe_windows, charts, data, fed_days, japan, japan_gap, preview, real_yields, report, site, term_premium, yield_split
from .data import PROJECT_DIR

log = logging.getLogger(__name__)
CHART_DIR = PROJECT_DIR / "docs"


def _load(args):
    kw = {"offline": args.offline, "max_age_hours": 0 if args.refresh else 12}
    curve = data.daily_curve(**kw)
    monthly = data.monthly(**kw)
    return curve, data.spreads(curve), monthly


def _japan_curve(args):
    return japan.daily_curve(offline=getattr(args, "offline", False),
                             max_age_hours=0 if getattr(args, "refresh", False) else 12)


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


def cmd_term_premium(args) -> int:
    kw = {"offline": args.offline, "max_age_hours": 0 if args.refresh else 12}
    stats = term_premium.summary(term_premium.load(**kw))
    one_month = stats["term_premium_1m_bp"]
    one_year = stats["term_premium_1y_bp"]
    month_text = f"{one_month:+.0f}" if one_month is not None else "n/a"
    year_text = f"{one_year:+.0f}" if one_year is not None else "n/a"
    print(
        f"10y term premium {stats['term_premium']:.2f}% "
        f"(expectations {stats['expectations']:.2f}%); "
        f"term premium 1m {month_text} bp, 1y {year_text} bp; "
        f"{stats['percentile']:.0f}th percentile [{stats['date']:%Y-%m-%d}]"
    )
    return 0


def cmd_charts(args, loaded=None, gilt_spreads=None, japan_curve=None) -> int:
    curve, spreads, monthly = loaded or _load(args)
    if gilt_spreads is None:
        try:
            gilt_spreads = preview.gilt_spreads(offline=args.offline,
                                                max_age_hours=0 if args.refresh else 12)
        except Exception as exc:
            log.warning("UK gilt data unavailable (%s); skipping gilt slope chart", exc)
    CHART_DIR.mkdir(exist_ok=True)
    usrec = monthly["usrec"]
    paths = [charts.spread_history(spreads, usrec, CHART_DIR / "spread_history.png")]
    history = None
    try:
        history = term_premium.load(offline=args.offline,
                                    max_age_hours=0 if args.refresh else 12)
    except Exception as exc:  # FRED returned 403 for THREEFYTP10 on 21 Dec 2026
        log.warning("Term premium data unavailable (%s); skipping term premium chart", exc)
    if gilt_spreads is not None:
        paths.append(charts.gilt_slope(gilt_spreads, spreads, CHART_DIR / "gilt_slope.png"))
    if japan_curve is None:
        try:
            japan_curve = _japan_curve(args)
        except Exception as exc:
            log.warning("Japan JGB data unavailable (%s); skipping JGB curve chart", exc)
    if japan_curve is not None:
        paths.append(charts.japan_curve(japan_curve, CHART_DIR / "japan_curve.png"))
        try:  # an extra chart must never stop the daily run
            levels = japan_gap.gap(curve["10y"], japan_curve["10y"])
            if japan_gap.finding(levels):
                paths.append(charts.us_japan_gap(levels, japan_gap.rises_in(levels),
                                                 CHART_DIR / "us_japan_gap.png"))
        except (KeyError, IndexError, ValueError) as exc:
            log.warning("US-Japan gap chart unavailable (%s)", exc)
    if history is not None:
        paths.append(charts.term_premium(history, usrec, CHART_DIR / "term_premium.png"))
    paths.extend([
        charts.curve_snapshots(curve, spreads, CHART_DIR / "curve_snapshots.png"),
        charts.recession_probability(analysis.recession_model(monthly), usrec,
                                     CHART_DIR / "recession_probability.png"),
        charts.lead_times(_episodes(spreads, monthly), CHART_DIR / "lead_times.png"),
    ])
    for p in paths:
        print(f"chart: {p.relative_to(PROJECT_DIR)}")
    return 0


def cmd_real(args) -> int:
    yields, summary = real_yields.fetch(
        offline=args.offline, max_age_hours=0 if args.refresh else 12
    )
    CHART_DIR.mkdir(exist_ok=True)
    charts.real_breakeven(yields, CHART_DIR / "real_breakeven.png")
    print(real_yields.format_summary(summary))
    return 0


def cmd_report(args, loaded=None) -> int:
    curve, spreads, monthly = loaded or _load(args)
    gilt_curve = None
    try:
        _, gilt_curve = boe_days.load(offline=args.offline)
    except Exception as exc:
        log.warning("UK gilt data unavailable for findings (%s)", exc)
    text = report.findings(curve, spreads, _episodes(spreads, monthly),
                           analysis.recession_model(monthly), monthly["usrec"],
                           gilt_curve=gilt_curve)
    out = report.write(text)
    print(f"report: {out.relative_to(PROJECT_DIR)} (README findings updated)")
    return 0


def cmd_check(args, loaded=None, japan_curve=None) -> int:
    curve, spreads, _ = loaded or _load(args)
    state = alerts.load_state()
    found, new_state = alerts.evaluate(spreads, state, move_bp=args.move_bp)
    alerts.deliver(found, desktop=not args.no_notify)
    alerts.save_state(new_state)
    as_of = curve.dropna(how="all").index[-1].date()
    stale = data.is_stale(as_of)
    if stale:
        print(f"check failed: latest daily curve observation is stale ({as_of:%d %B %Y})")
    if japan_curve is None:
        try:
            japan_curve = _japan_curve(args)
        except Exception as exc:
            print(f"check failed: Japan JGB data unavailable ({exc})")
            stale = True
    if japan_curve is not None:
        observations = japan_curve.dropna(subset=["2y", "10y"])
        if observations.empty:
            print("check failed: Japan JGB data has no complete 2y-10y observations")
            stale = True
        else:
            japan_as_of = observations.index[-1].date()
            if data.is_stale(japan_as_of):
                print(f"check failed: latest Japan JGB observation is stale ({japan_as_of:%d %B %Y})")
                stale = True
    if not state:
        print("first run: baseline saved (inversion alerts compare against it from the next run)")
    elif not found:
        print("no alerts")
    return int(stale)


def cmd_site(args, loaded=None, japan_curve=None) -> int:
    curve, spreads, monthly = loaded or _load(args)
    fed_results = None
    try:
        fed_results = fed_days.fetch_fed_days(
            offline=args.offline, max_age_hours=0 if args.refresh else 12
        )
    except Exception as exc:
        log.warning("Fed decision-day data unavailable (%s)", exc)
    gilt_curve = boe_results = boe_split = None
    try:
        bank_rate, gilt_curve = boe_days.load(offline=args.offline)
        boe_results = boe_days.calculate_boe_days(bank_rate, gilt_curve)
    except Exception as exc:
        log.warning("BoE decision-day data unavailable (%s)", exc)
    if gilt_curve is not None:
        try:
            windows = boe_windows.load(offline=args.offline)
            boe_split = boe_windows.split_days(windows, gilt_curve), boe_windows.ends_early(windows)
        except Exception as exc:
            log.warning("BoE announcement windows unavailable (%s)", exc)
    if japan_curve is None:
        try:
            japan_curve = _japan_curve(args)
        except Exception as exc:
            log.warning("Japan JGB data unavailable (%s); site will omit the JGB section", exc)
    real_section = real_finding = ""
    try:
        us, uk, auction = yield_split.load_all(offline=args.offline,
                                               max_age_hours=0 if args.refresh else 12)
        real_section = yield_split.section(us, uk, auction, japan_curve)
        real_finding = yield_split.finding(us, uk, auction, japan_curve)
    except Exception as exc:
        log.warning("Real yield section unavailable (%s)", exc)
    out = site.build(curve, spreads, monthly, _episodes(spreads, monthly),
                     analysis.recession_model(monthly), japan_curve=japan_curve,
                     gilt_curve=gilt_curve, fed_decisions=fed_results,
                     boe_decisions=boe_results, boe_split=boe_split, real_section=real_section,
                     real_finding=real_finding)
    print(f"site: {out.relative_to(PROJECT_DIR)}")
    return 0


def cmd_run(args) -> int:
    loaded = _load(args)
    cmd_check(args, loaded)
    cmd_charts(args, loaded)
    cmd_report(args, loaded)
    cmd_site(args, loaded)
    return 0


def cmd_preview(args) -> int:
    print(preview.render(preview.fetch_all()))
    return 0


def cmd_call(args) -> int:
    c = preview.add_call(args.what, args.consensus, args.mine, args.why)
    print(f"logged: {c['what']} after {c['last_period']}: consensus {c['consensus']}, you {c['mine']}")
    print("check it after the release with: ycm calls")
    return 0


def cmd_calls(args) -> int:
    print(preview.render_calls(preview.update_calls()))
    return 0


def cmd_fed_days(args) -> int:
    try:
        results = fed_days.fetch_fed_days(
            offline=args.offline, max_age_hours=0 if args.refresh else 12
        )
    except FileNotFoundError as exc:
        print(f"fed-days skipped: {exc}")
        return 0

    print(results.to_string(index=False))
    print(
        "Percentiles and two-sided empirical p-values use 10,000 resamples of ordinary "
        "business-day moves for the same tenor since the first decision in the data; n is the number of ordinary daily moves. "
        "Many tests are being run, so a few low p-values are expected by chance."
    )
    out = PROJECT_DIR / "docs" / "fed_days.md"
    out.parent.mkdir(parents=True, exist_ok=True)
    out.write_text(f"# Fed decision days\n\n{fed_days.markdown_report(results)}", encoding="utf-8")
    print(f"report: {out.relative_to(PROJECT_DIR)}")
    return 0


def cmd_boe_days(args) -> int:
    bank_rate, gilts = boe_days.load(offline=args.offline)
    changes = boe_days.calculate_boe_days(bank_rate, gilts)
    for summary in boe_days.summarise(changes):
        print(summary)
    print(
        "Percentiles and two-sided empirical p-values use 10,000 resamples of ordinary "
        "business-day moves for the same tenor since the first decision in the data; n is the number of ordinary daily moves. "
        "Many tests are being run, so a few low p-values are expected by chance."
    )
    return 0


def cmd_boe_windows(args) -> int:
    _, gilts = boe_days.load(offline=args.offline)
    windows = boe_windows.load(offline=args.offline, max_age_hours=0 if args.refresh else 24 * 7)
    print(boe_windows.report(boe_windows.split_days(windows, gilts), windows))
    return 0


def cmd_split(args) -> int:
    us, uk, auction = yield_split.load_all(offline=args.offline,
                                           max_age_hours=0 if args.refresh else 12)
    print(yield_split.report(us, uk, args.start, args.end))
    if auction:
        print(f"Japan 10-year real yield: {auction['real']:.3f}% (auction on {auction['date']})")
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
    sub.add_parser("term-premium", parents=[common],
                   help="latest Kim-Wright 10-year term premium and expectations")
    sub.add_parser("charts", parents=[common], help="regenerate PNG charts in docs/")
    sub.add_parser("real", parents=[common],
                   help="show 10-year real yield and breakeven inflation")
    sub.add_parser("report", parents=[common], help="write reports/latest.md and update README findings")
    for name in ("check", "run"):
        sp = sub.add_parser(name, parents=[common], help="evaluate alert rules" if name == "check"
                            else "check alerts, then charts and report (the daily job)")
        sp.add_argument("--move-bp", type=float, default=15,
                        help="alert when a spread moves this many bp in 5 trading days (default 15)")
        sp.add_argument("--no-notify", action="store_true", help="no desktop notification")
    sub.add_parser("site", parents=[common], help="build the website in docs/index.html")
    sub.add_parser("preview", help="UK pre-release checklist: CPI, pay, gilts, sterling, oil")
    cp = sub.add_parser("call", help="log your call against consensus before a UK release")
    cp.add_argument("what", choices=sorted(preview.CALLABLE))
    cp.add_argument("--consensus", type=float, required=True)
    cp.add_argument("--mine", type=float, required=True)
    cp.add_argument("--why", required=True, help="one line: what you think and why")
    sub.add_parser("calls", help="score your logged calls once the actual number is out")
    sub.add_parser("fed-days", parents=[common],
                   help="Treasury yield moves around Fed rate decisions")
    sub.add_parser("boe-days", parents=[common],
                   help="UK gilt yield moves around Bank Rate decisions")
    sub.add_parser("boe-windows", parents=[common],
                   help="split decision-day gilt moves into the announcement and everything else")
    sp = sub.add_parser("split", parents=[common],
                        help="split long yields into the real yield and priced-in inflation")
    sp.add_argument("--start", help="YYYY-MM-DD (default: a year before the latest data)")
    sp.add_argument("--end", help="YYYY-MM-DD (default: the latest data)")
    args = p.parse_args(argv)
    logging.basicConfig(level=logging.INFO if getattr(args, "verbose", False) else logging.WARNING,
                        format="%(levelname)s %(message)s")
    handler = {"status": cmd_status, "episodes": cmd_episodes,
               "term-premium": cmd_term_premium, "charts": cmd_charts,
               "real": cmd_real,
               "report": cmd_report, "check": cmd_check, "run": cmd_run,
               "site": cmd_site, "preview": cmd_preview, "call": cmd_call, "calls": cmd_calls,
               "fed-days": cmd_fed_days, "boe-days": cmd_boe_days,
               "boe-windows": cmd_boe_windows, "split": cmd_split}[args.cmd]
    return handler(args)


if __name__ == "__main__":
    sys.exit(main())
