import pandas as pd
import pytest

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
    assert hike["after_date"] == pd.Timestamp("2024-01-08")
    assert hike["5y_change_bp"] == pytest.approx(20)
    assert hike["10y_change_bp"] == pytest.approx(10)
    assert hike["20y_change_bp"] == pytest.approx(5)
    assert hike["5s20s_change_bp"] == pytest.approx(-15)

    cut = result.loc[pd.Timestamp("2024-01-09")]
    assert cut["move_bp"] == pytest.approx(-25)
    assert cut["5y_change_bp"] == pytest.approx(-30)
    assert cut["10y_change_bp"] == pytest.approx(-20)
    assert cut["20y_change_bp"] == pytest.approx(-10)
    assert cut["5s20s_change_bp"] == pytest.approx(20)


def test_calculate_boe_days_skips_decisions_at_yield_series_edges():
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
    from ycm import preview
    from ycm.preview import Series

    monkeypatch.setattr(
        preview,
        "boe",
        lambda: [
            Series("Bank Rate", [("04/Jan/2024", 5.0)]),
            Series("Gilt 5y", [("04/Jan/2024", 4.0)]),
            Series("Gilt 10y", [("04/Jan/2024", 4.5)]),
            Series("Gilt 20y", [("04/Jan/2024", 4.8)]),
        ],
    )

    bank_rate, gilts = load()

    assert bank_rate.iloc[0] == 5.0
    assert gilts.loc["2024-01-04"].to_dict() == {"5y": 4.0, "10y": 4.5, "20y": 4.8}


def test_load_offline_raises_clear_error():
    with pytest.raises(FileNotFoundError, match="No cached BoE Bank Rate data"):
        load(offline=True)
