import pandas as pd
import pytest

from ycm import boe_days, cli, preview
from ycm.boe_days import calculate_boe_days, load, summarise


def test_calculate_boe_days_tracks_hikes_cuts_and_curve_direction():
    bank_rate = pd.Series(
        [5.0, 5.25, 5.25, 5.0],
        index=pd.to_datetime(["2024-01-04", "2024-01-05", "2024-01-08", "2024-01-09"]),
    )
    gilts = pd.DataFrame(
        {
            "5y": [4.0, 4.1, 4.2, 4.0, 3.9],
            "10y": [4.5, 4.55, 4.6, 4.5, 4.4],
            "20y": [4.8, 4.82, 4.85, 4.8, 4.75],
        },
        index=pd.to_datetime([
            "2024-01-04", "2024-01-05", "2024-01-08", "2024-01-09", "2024-01-10",
        ]),
    )

    result = calculate_boe_days(bank_rate, gilts).set_index("date")

    hike = result.loc[pd.Timestamp("2024-01-05")]
    assert hike["move_bp"] == pytest.approx(25)
    assert hike["before_date"] == pd.Timestamp("2024-01-04")
    assert hike["after_date"] == pd.Timestamp("2024-01-05")
    assert hike["5y_change_bp"] == pytest.approx(10)
    assert hike["10y_change_bp"] == pytest.approx(5)
    assert hike["20y_change_bp"] == pytest.approx(2)
    assert hike["5s20s_change_bp"] == pytest.approx(-8)

    cut = result.loc[pd.Timestamp("2024-01-09")]
    assert cut["move_bp"] == pytest.approx(-25)
    assert cut["before_date"] == pd.Timestamp("2024-01-08")
    assert cut["after_date"] == pd.Timestamp("2024-01-09")
    assert cut["5y_change_bp"] == pytest.approx(-20)
    assert cut["10y_change_bp"] == pytest.approx(-10)
    assert cut["20y_change_bp"] == pytest.approx(-5)
    assert cut["5s20s_change_bp"] == pytest.approx(15)


def test_calculate_boe_days_skips_decisions_at_yield_series_edges(monkeypatch):
    monkeypatch.setattr(boe_days, "MPC_DATES", ())
    bank_rate = pd.Series(
        [5.0, 5.25, 5.0],
        index=pd.to_datetime(["2024-01-04", "2024-01-05", "2024-01-09"]),
    )
    gilts = pd.DataFrame(
        {"5y": [4.0, 4.1], "10y": [4.5, 4.55], "20y": [4.8, 4.82]},
        index=pd.to_datetime(["2024-01-05", "2024-01-08"]),
    )

    result = calculate_boe_days(bank_rate, gilts)

    assert result.empty


def test_scheduled_hold_is_included_and_uses_decision_day_yield(monkeypatch):
    monkeypatch.setattr(boe_days, "MPC_DATES", (pd.Timestamp("2024-01-05").date(),))
    bank_rate = pd.Series(
        [5.0, 5.0],
        index=pd.to_datetime(["2024-01-04", "2024-01-05"]),
    )
    gilts = pd.DataFrame(
        {"5y": [4.0, 4.1], "10y": [4.5, 4.55], "20y": [4.8, 4.82]},
        index=pd.to_datetime(["2024-01-04", "2024-01-05"]),
    )

    result = calculate_boe_days(bank_rate, gilts)

    assert len(result) == 1
    assert result.iloc[0]["move_bp"] == 0
    assert result.iloc[0]["after_date"] == pd.Timestamp("2024-01-05")
    assert result.iloc[0]["5y_change_bp"] == pytest.approx(10)
    assert summarise(result)[0].startswith("2024-01-05: +0bp hold")


def test_summarise_returns_latest_decisions_in_plain_english():
    bank_rate = pd.Series(
        [5.0, 5.25, 5.0],
        index=pd.to_datetime(["2024-01-04", "2024-01-05", "2024-01-09"]),
    )
    gilts = pd.DataFrame(
        {
            "5y": [4.0, 4.1, 4.2, 4.0],
            "10y": [4.5, 4.55, 4.6, 4.5],
            "20y": [4.8, 4.82, 4.85, 4.8],
        },
        index=pd.to_datetime(["2024-01-04", "2024-01-08", "2024-01-09", "2024-01-10"]),
    )
    result = calculate_boe_days(bank_rate, gilts)

    summaries = summarise(result)

    assert summaries[0].startswith("2024-01-09: -25bp cut")
    assert summaries[1].startswith("2024-01-05: +25bp hike")


def test_load_reuses_preview_boe_and_returns_four_series(monkeypatch):
    urls = []
    raw = (
        "Date,IUDBEDR,IUDSNZC,IUDMNZC,IUDLNZC\n"
        "04/Jan/2008,5.0,4.0,4.5,4.8\n"
        "05/Jan/2008,5.0,4.1,4.55,4.82\n"
    )
    monkeypatch.setattr(preview, "_get", lambda url: urls.append(url) or raw.encode())

    bank_rate, gilts = load()

    assert "Datefrom=01/Jan/2008" in urls[0]
    assert "IUDBEDR,IUDSNZC,IUDMNZC,IUDLNZC" in urls[0]
    assert bank_rate.loc["2008-01-04"] == 5.0
    assert gilts.loc["2008-01-04"].to_dict() == {"5y": 4.0, "10y": 4.5, "20y": 4.8}


def test_load_offline_raises_clear_error():
    with pytest.raises(FileNotFoundError, match="No cached long-history BoE Bank Rate data"):
        load(offline=True)


def test_boe_days_cli_prints_recent_summaries(monkeypatch, capsys):
    bank_rate = pd.Series([5.0], index=pd.to_datetime(["2024-01-05"]))
    gilts = pd.DataFrame(
        {"5y": [4.0], "10y": [4.5], "20y": [4.8]},
        index=pd.to_datetime(["2024-01-05"]),
    )
    expected = ["2024-01-05: +25bp hike, yields moved"]
    monkeypatch.setattr(boe_days, "load", lambda offline=False: (bank_rate, gilts))
    monkeypatch.setattr(boe_days, "calculate_boe_days", lambda *_: pd.DataFrame())
    monkeypatch.setattr(boe_days, "summarise", lambda _: expected)

    assert cli.main(["boe-days"]) == 0
    lines = capsys.readouterr().out.strip().splitlines()
    assert lines[0] == expected[0]
    assert "expected by chance" in lines[-1]
