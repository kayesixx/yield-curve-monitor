from ycm import preview
from ycm.preview import Series


def test_signal_direction_follows_pressure_map():
    up = Series("CPI services", [("Sep", 3.4), ("Oct", 3.7)])
    assert preview.signal(up, 1) == 1
    jobs = Series("Unemployment rate", [("Jul", 4.7), ("Aug", 4.9)])
    assert preview.signal(jobs, 1) == -1  # rising unemployment eases pressure
    flat = Series("CPI core", [("Sep", 2.8), ("Oct", 2.8)])
    assert preview.signal(flat, 1) == 0
    assert preview.signal(Series("Gilt 10y", [("a", 5.0), ("b", 5.2)]), 1) == 0  # no view


def test_score():
    base = {"consensus": 3.6, "mine": 3.7}
    assert preview.score(base | {"actual": 3.8}).startswith("HIT")
    assert preview.score(base | {"actual": 3.5}).startswith("MISS")
    assert preview.score(base | {"actual": 3.6}).startswith("MISS")
    assert preview.score({"consensus": 3.6, "mine": 3.6, "actual": 3.9}).startswith("no view")


def test_update_calls_fills_actual_only_after_release(tmp_path, monkeypatch):
    monkeypatch.setattr(preview, "CALLS", tmp_path / "calls.json")
    preview.save_calls([{"what": "cpi", "series": "CPI headline", "made": "2026-12-11",
                         "last_period": "2026 Oct", "consensus": 3.6, "mine": 3.7,
                         "why": "x", "actual": None}])
    before = Series("CPI headline", [("2026 Sep", 3.5), ("2026 Oct", 3.6)])
    assert preview.update_calls(lambda _: before)[0]["actual"] is None
    after = Series("CPI headline", before.points + [("2026 Nov", 3.8)])
    call = preview.update_calls(lambda _: after)[0]
    assert call["actual"] == 3.8 and call["period"] == "2026 Nov"
    assert "1/1" in preview.render_calls([call])
