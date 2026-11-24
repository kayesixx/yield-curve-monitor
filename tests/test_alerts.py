from datetime import date

import pandas as pd

from ycm import alerts


def frame(values, start="2026-01-05"):
    idx = pd.bdate_range(start, periods=len(values))
    return pd.DataFrame({"2s10s": values}, index=idx, dtype=float)


def kinds(found):
    return [a.kind for a in found]


def test_first_run_is_silent_baseline():
    df = frame([10] * 10)
    found, state = alerts.evaluate(df, {}, today=df.index[-1].date())
    assert found == []
    assert state["2s10s"]["inverted"] is False


def test_inversion_and_uninversion():
    df = frame([10] * 10)
    _, state = alerts.evaluate(df, {}, today=df.index[-1].date())
    df2 = frame([10] * 9 + [-3])
    found, state = alerts.evaluate(df2, state, move_bp=100, today=df2.index[-1].date())
    assert kinds(found) == ["inverted"] and found[0].urgent
    df3 = frame([10] * 9 + [-3] + [2])
    found, _ = alerts.evaluate(df3, state, move_bp=100, today=df3.index[-1].date())
    assert kinds(found) == ["un-inverted"]


def test_big_move_alerts_once_per_date():
    df = frame([50] * 10 + [30])
    found, state = alerts.evaluate(df, {}, move_bp=15, today=df.index[-1].date())
    assert kinds(found) == ["big move"] and "flattened 20 bp" in found[0].message
    again, _ = alerts.evaluate(df, state, move_bp=15, today=df.index[-1].date())
    assert again == []


def test_stale_data():
    df = frame([10] * 10)
    found, state = alerts.evaluate(df, {}, today=date(2026, 3, 1))
    assert kinds(found) == ["stale data"]
    again, _ = alerts.evaluate(df, state, today=date(2026, 3, 2))
    assert again == []


def test_state_roundtrip(tmp_path):
    p = tmp_path / "s.json"
    alerts.save_state({"2s10s": {"inverted": True, "bp": -4.0, "date": "2026-01-01"}}, p)
    assert alerts.load_state(p)["2s10s"]["bp"] == -4.0
    assert alerts.load_state(tmp_path / "missing.json") == {}


def test_deliver_writes_log(tmp_path, capsys):
    log = tmp_path / "alerts.log"
    alerts.deliver([alerts.Alert("2s10s", "inverted", "test message")], desktop=False, log_path=log)
    assert "test message" in log.read_text()
    assert "[ALERT] test message" in capsys.readouterr().out
