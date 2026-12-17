import logging

import pandas as pd

from ycm import cli


def test_run_continues_without_gilt_data(tmp_path, monkeypatch, caplog):
    root = tmp_path
    charts_dir = root / "docs"
    monkeypatch.setattr(cli, "PROJECT_DIR", root)
    monkeypatch.setattr(cli, "CHART_DIR", charts_dir)
    monkeypatch.setattr(cli, "_load", lambda _: (
        pd.DataFrame(), pd.DataFrame({"3m10y": [1]}, index=pd.to_datetime(["2000-01-03"])),
        {"usrec": pd.Series(dtype=float)},
    ))
    monkeypatch.setattr(cli.term_premium, "load", lambda **_: pd.DataFrame())
    monkeypatch.setattr(cli.preview, "gilt_spreads",
                        lambda **_: (_ for _ in ()).throw(OSError("BoE unavailable")))
    monkeypatch.setattr(cli, "cmd_check", lambda *_: 0)
    monkeypatch.setattr(cli, "cmd_report", lambda *_: 0)
    monkeypatch.setattr(cli, "cmd_site", lambda *_: 0)
    monkeypatch.setattr(cli.analysis, "recession_model", lambda _: None)
    monkeypatch.setattr(cli, "_episodes", lambda *_: {})

    built = []

    def chart(name):
        def build(*_, **__):
            built.append(name)
            return charts_dir / f"{name}.png"
        return build

    monkeypatch.setattr(cli.charts, "spread_history", chart("spread_history"))
    monkeypatch.setattr(cli.charts, "term_premium", chart("term_premium"))
    monkeypatch.setattr(cli.charts, "curve_snapshots", chart("curve_snapshots"))
    monkeypatch.setattr(cli.charts, "recession_probability", chart("recession_probability"))
    monkeypatch.setattr(cli.charts, "lead_times", chart("lead_times"))
    monkeypatch.setattr(cli.charts, "gilt_slope", chart("gilt_slope"))

    args = type("Args", (), {"offline": False, "refresh": False})()
    with caplog.at_level(logging.WARNING, logger="ycm.cli"):
        assert cli.cmd_run(args) == 0

    assert built == ["spread_history", "term_premium", "curve_snapshots",
                     "recession_probability", "lead_times"]
    assert "skipping gilt slope chart" in caplog.text
