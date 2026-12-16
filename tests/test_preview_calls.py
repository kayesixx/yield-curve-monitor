from datetime import date

from ycm import preview
from ycm.preview import Series


def test_signal_and_render_with_temporary_calls_file(tmp_path, monkeypatch):
    monkeypatch.setattr(preview, "CALLS", tmp_path / "calls.json")
    monkeypatch.setattr(
        preview, "ons",
        lambda name: Series(name, [("2026 Oct", 3.5), ("2026 Nov", 3.7)]),
    )

    call = preview.add_call("cpi", 3.6, 3.8, "services remain elevated", today=date(2026, 12, 1))
    data = {
        "CPI headline": Series(
            "CPI headline", [("2026 Oct", 3.5), ("2026 Nov", 3.7)], "17 Dec 2026",
        ),
        "CPI services": Series("CPI services", [("2026 Oct", 4.5), ("2026 Nov", 4.7)]),
    }
    rendered = preview.render(data, today=date(2026, 12, 1))

    assert call["series"] == "CPI headline"
    assert preview.load_calls() == [call]
    assert preview.signal(data["CPI services"], 1) == 1
    assert "UK release preview" in rendered
    assert "↑ pressure" in rendered
    assert "Open calls" in rendered
    assert "services remain elevated" in rendered


def test_score_call_outcomes():
    base = {"consensus": 3.6, "mine": 3.8}
    assert preview.score(base | {"actual": 3.9}) == "HIT: right side of consensus"
    assert preview.score(base | {"actual": 3.5}) == "MISS: wrong side of consensus"
    assert preview.score(base | {"actual": 3.6}) == "MISS: came in on consensus"
    assert preview.score({"consensus": 3.6, "mine": 3.6, "actual": 3.9}) == (
        "no view (matched consensus)"
    )


def test_update_calls_uses_injected_fetch_and_records_next_period(tmp_path, monkeypatch):
    monkeypatch.setattr(preview, "CALLS", tmp_path / "calls.json")
    preview.save_calls([{
        "what": "cpi", "series": "CPI headline", "made": "2026-12-01",
        "last_period": "2026 Oct", "consensus": 3.6, "mine": 3.8,
        "why": "services remain elevated", "actual": None,
    }])
    fetched = []

    def fetch(name):
        fetched.append(name)
        return Series(name, [("2026 Oct", 3.5), ("2026 Nov", 3.7)])

    calls = preview.update_calls(fetch=fetch)

    assert fetched == ["CPI headline"]
    assert calls[0]["actual"] == 3.7
    assert calls[0]["period"] == "2026 Nov"
