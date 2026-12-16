from datetime import date

import pandas as pd

from ycm import alerts, cli, data, site


def test_business_day_staleness_excludes_weekends_and_us_holidays():
    assert data.business_days_since(date(2026, 1, 2), date(2026, 1, 5)) == 1
    assert data.business_days_since(date(2026, 12, 24), date(2026, 12, 30)) == 3
    assert not data.is_stale(date(2026, 12, 23), date(2026, 12, 30))
    assert data.is_stale(date(2026, 12, 22), date(2026, 12, 30))


def test_site_shows_data_date_and_stale_banner(tmp_path, monkeypatch):
    as_of = date(2000, 1, 1)
    curve = pd.DataFrame({"2y": [4.0]}, index=[pd.Timestamp(as_of)])
    monkeypatch.setattr(site, "us_section", lambda *args: ("US content", [], ""))
    monkeypatch.setattr(site.preview, "fetch_all", lambda: {})
    out = tmp_path / "index.html"

    site.build(curve, pd.DataFrame(), pd.DataFrame(), {}, None, out=out)

    html = out.read_text()
    assert "Data as of 01 January 2000 · built " in html
    assert " UTC</p>" in html
    assert ('class="stale-banner" role="status">Data may be stale: last observation '
            '01 January 2000</div>') in html


def test_check_returns_failure_for_stale_curve(monkeypatch, capsys):
    curve = pd.DataFrame({"2y": [4.0]}, index=[pd.Timestamp("2000-01-01")])
    spreads = pd.DataFrame({"2s10s": [10.0]}, index=curve.index)
    monkeypatch.setattr(alerts, "load_state", lambda: {})
    monkeypatch.setattr(alerts, "evaluate", lambda *args, **kwargs: ([], {}))
    monkeypatch.setattr(alerts, "deliver", lambda *args, **kwargs: None)
    monkeypatch.setattr(alerts, "save_state", lambda state: None)
    args = type("Args", (), {"move_bp": 15, "no_notify": True})()

    assert cli.cmd_check(args, (curve, spreads, pd.DataFrame())) == 1
    assert "check failed: latest daily curve observation is stale (01 January 2000)" in capsys.readouterr().out


def test_check_returns_failure_for_stale_japan_curve(monkeypatch, capsys):
    today = pd.Timestamp.today().normalize()
    curve = pd.DataFrame({"2y": [4.0]}, index=[today])
    spreads = pd.DataFrame({"2s10s": [10.0]}, index=curve.index)
    japan_curve = pd.DataFrame({"2y": [1.0], "10y": [2.0], "30y": [3.0]},
                               index=[pd.Timestamp("2000-01-03")])
    monkeypatch.setattr(alerts, "load_state", lambda: {})
    monkeypatch.setattr(alerts, "evaluate", lambda *args, **kwargs: ([], {}))
    monkeypatch.setattr(alerts, "deliver", lambda *args, **kwargs: None)
    monkeypatch.setattr(alerts, "save_state", lambda state: None)
    args = type("Args", (), {"move_bp": 15, "no_notify": True})()

    assert cli.cmd_check(args, (curve, spreads, pd.DataFrame()), japan_curve) == 1
    assert "check failed: latest Japan JGB observation is stale (03 January 2000)" in capsys.readouterr().out


def test_run_succeeds_after_stale_check_and_generates_outputs(monkeypatch, capsys):
    curve = pd.DataFrame({"2y": [4.0]}, index=[pd.Timestamp("2000-01-01")])
    spreads = pd.DataFrame({"2s10s": [10.0]}, index=curve.index)
    loaded = (curve, spreads, pd.DataFrame())
    args = type("Args", (), {"move_bp": 15, "no_notify": True})()
    monkeypatch.setattr(alerts, "load_state", lambda: {})
    monkeypatch.setattr(alerts, "evaluate", lambda *args, **kwargs: ([], {}))
    monkeypatch.setattr(alerts, "deliver", lambda *args, **kwargs: None)
    monkeypatch.setattr(alerts, "save_state", lambda state: None)
    monkeypatch.setattr(cli, "_load", lambda _: loaded)
    monkeypatch.setattr(cli, "cmd_charts", lambda *args: 0)
    monkeypatch.setattr(cli, "cmd_report", lambda *args: 0)
    monkeypatch.setattr(cli, "cmd_site", lambda *args: 0)

    assert cli.cmd_run(args) == 0
    assert "latest daily curve observation is stale" in capsys.readouterr().out
