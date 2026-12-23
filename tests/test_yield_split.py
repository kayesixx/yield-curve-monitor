"""All figures here are made up."""

from datetime import date, datetime
from io import BytesIO
from zipfile import ZipFile

import pandas as pd
import pytest
from openpyxl import Workbook

from ycm import cli, yield_split as ys


def frame(rows, maturities=(10,)):
    index = pd.to_datetime([r[0] for r in rows])
    return pd.DataFrame({f"{kind}_{m}": [r[i] for r in rows] for m in maturities
                         for i, kind in ((1, "nominal"), (2, "real"))}, index=index)


def move(nominal, real):
    day = pd.Timestamp("2026-01-02")
    return ys.Move(day, day, nominal, real, nominal - real)


def test_parts_add_up_and_points_become_basis_points():
    m = ys.split_move(frame([("2026-01-01", 4.00, 1.50), ("2026-06-01", 4.62, 1.75)]), "2026-01-01", "2026-06-01", 10)
    assert (m.nominal, m.real, m.inflation) == pytest.approx((62, 25, 37))
    assert m.real + m.inflation == pytest.approx(m.nominal)


def test_weekend_uses_the_last_day_with_both_yields():
    yields = frame([("2026-01-01", 4.0, 1.0), ("2026-01-08", 4.1, 1.1), ("2026-01-09", 4.2, None)])
    m = ys.split_move(yields, "2026-01-03", "2026-01-11", 10)
    assert (m.start, m.end) == (pd.Timestamp("2026-01-01"), pd.Timestamp("2026-01-08"))
    with pytest.raises(ValueError, match="on or before"):
        ys.split_move(yields, "2025-12-31", "2026-01-11", 10)


@pytest.mark.parametrize("nominal, real, expected", [
    (54, 51, "The US 10-year yield rose 54bp, more of it from the real yield (+51bp of +54bp)."),
    (-30, -10, "The US 10-year yield fell 30bp, more of it from priced-in inflation (−20bp of −30bp)."),
    (40, 20, "The US 10-year yield rose 40bp, split evenly between the real yield and priced-in inflation (+20bp each)."),
    (86, 95, "The US 10-year yield rose 86bp: the real yield rose 95bp and priced-in inflation fell 9bp, so the real yield did more."),
    (-5, 10, "The US 10-year yield fell 5bp: the real yield rose 10bp and priced-in inflation fell 15bp, so priced-in inflation did more."),
    (0, 12, "The US 10-year yield did not move: the real yield rose 12bp and priced-in inflation fell 12bp, which cancelled out."),
    (32, 32.2, "The US 10-year yield rose 32bp, all of it the real yield."),
    (0.2, 0.1, "The US 10-year yield did not move, and neither did either part."),
])
def test_sentence_follows_the_numbers(nominal, real, expected):
    assert ys.sentence("US", 10, move(nominal, real)) == expected


def workbook(days, columns):
    book = Workbook()
    sheet = book.active
    sheet.title = "4. spot curve"
    sheet.append([None, "UK made-up curve"])
    sheet.append(["Maturity"])
    sheet.append(["years:", *columns])
    sheet.append(["#VALUE!"])
    for day, values in days:
        sheet.append([day, *values])
    sheet.append([None] * 3)
    out = BytesIO()
    book.save(out)
    return out.getvalue()


def zipped(files):
    out = BytesIO()
    with ZipFile(out, "w") as archive:
        for name, raw in files.items():
            archive.writestr(name, raw)
    return out.getvalue()


@pytest.fixture
def bank(tmp_path, monkeypatch):
    """A made-up Bank of England site: a current-month file, and an archive in two files each."""
    monkeypatch.setattr(ys, "UK_CACHE", tmp_path / "uk.csv")
    monkeypatch.setattr(ys, "UK_HISTORY_DAYS", 400)
    today = pd.Timestamp.today().normalize()
    month, before, old = today - pd.Timedelta(days=3), today - pd.Timedelta(days=5), today - pd.Timedelta(days=500)
    cols = [2.5, 5, 10, 30]

    def book(day, base):
        return workbook([(day.to_pydatetime(), [9, base, base + 1, base + 2])], cols)

    urls = {
        ys.BOE_LATEST: zipped({"GLC Nominal daily data current month.xlsx": book(month, 4.0),
                               "GLC Real daily data current month.xlsx": book(month, 1.0),
                               "GLC Inflation daily data current month.xlsx": b"not read"}),
        ys.BOE_ARCHIVE["nominal"]: zipped({"GLC Nominal daily data_2016 to 2024.xlsx": book(old, 3.0),
                                           "GLC Nominal daily data_2025 to present.xlsx": book(before, 3.5)}),
        ys.BOE_ARCHIVE["real"]: zipped({"GLC Real daily data_2016 to 2024.xlsx": book(old, 0.2),
                                        "GLC Real daily data_2025 to present.xlsx": book(before, 0.8)}),
    }
    asked = []

    def get(url, timeout=25):
        asked.append(url)
        return urls[url]

    monkeypatch.setattr(ys.preview, "_get", get)
    return asked, month, before


def test_uk_joins_current_month_to_archive_then_leaves_the_archive_alone(bank):
    asked, month, before = bank
    curve = ys.uk_yields(max_age_hours=0)
    assert list(curve.index) == [before, month]
    assert curve.loc[month, "nominal_30"] == 6.0 and curve.loc[before, "real_10"] == 1.8
    assert len(asked) == 3
    again = ys.uk_yields(max_age_hours=0)
    assert asked[3:] == [ys.BOE_LATEST]
    pd.testing.assert_frame_equal(again, curve, check_freq=False)


def test_uk_failure_uses_the_saved_copy_or_says_so(bank, monkeypatch):
    def fail(*args, **kwargs):
        raise OSError("down")

    monkeypatch.setattr(ys.preview, "_get", fail)
    with pytest.raises(RuntimeError, match="down"):
        ys.uk_yields(max_age_hours=0)
    saved = pd.DataFrame({"nominal_10": [4.0], "real_10": [1.0]}, index=pd.DatetimeIndex(["2026-01-02"], name="date"))
    saved.to_csv(ys.UK_CACHE)
    assert ys.uk_yields(max_age_hours=0).loc["2026-01-02", "real_10"] == 1.0


CALENDAR = """<table><tr><td>Nov. 12, 2026</td><td>5-year Bonds</td><td><a href="https://x/eresul/eresul20261112.htm">Detail</a></td></tr>
<tr><td>Nov. 16, 2026</td><td>10-year Inflation-Indexed Bonds(31)</td><td><a href="https://x/auct20261109e.htm">Detail</a></td>
<td><a href="https://x/eresul/eresul20261116.htm">Detail</a></td></tr></table>"""
RESULT = """<table><tr><th>Security</th><th>Auction Date</th><th>Yield at the<br>Lowest Accepted Price</th></tr>
<tr><td>10-year Inflation-Indexed Bonds</td><td>11/16/2026</td><td>1.234%</td></tr></table>"""


def test_japan_looks_back_to_the_last_auction(tmp_path, monkeypatch):
    monkeypatch.setattr(ys, "JAPAN_CACHE", tmp_path / "japan.json")
    pages = {ys.MOF_CALENDAR.format(date(2027, 1, 1)): "<table></table>",
             ys.MOF_CALENDAR.format(date(2026, 12, 1)): CALENDAR.replace("Inflation-Indexed", "Climate"),
             ys.MOF_CALENDAR.format(date(2026, 11, 1)): CALENDAR,
             "https://x/eresul/eresul20261116.htm": RESULT}
    monkeypatch.setattr(ys.japan, "_download", lambda url: pages[url].encode())
    found = ys.japan_auction(max_age_hours=0, today=date(2027, 1, 5))
    assert (found["date"], found["real"]) == ("2026-11-16", 1.234)

    monkeypatch.setattr(ys.japan, "_download", lambda url: b"<html>error page</html>")
    assert ys.japan_auction(max_age_hours=0) == found
    ys.JAPAN_CACHE.unlink()
    with pytest.raises(RuntimeError, match="no inflation-indexed auction"):
        ys.japan_auction(max_age_hours=0)


US = frame([("2025-01-02", 4.0, 2.0), ("2026-01-02", 4.5, 2.4)], (10, 30))
UK = frame([("2025-01-02", 4.0, 1.0), ("2026-01-02", 4.6, 1.2)], (5, 10, 30))
AUCTION = {"date": "2026-01-05", "real": 1.0, "url": "https://x"}
JGB = pd.DataFrame({"10y": [2.2, 2.5]}, index=pd.to_datetime(["2026-01-05", "2026-01-09"]))


def test_section_pairs_japan_with_its_auction_day():
    page = ys.section(US, UK, AUCTION, JGB)
    assert "auction on 5 Jan 2026" in page and "2.20%" in page and "2.50%" not in page
    assert "RPI" in page and "Unavailable today" not in page
    assert "more of it from priced-in inflation (+40bp of +60bp)" in page


@pytest.mark.parametrize("missing, name", [(0, "US"), (1, "UK"), (2, "Japan")])
def test_each_source_can_fail_alone(monkeypatch, missing, name):
    def fail(**kwargs):
        raise OSError("down")

    loaders = [("us_yields", US), ("uk_yields", UK), ("japan_auction", AUCTION)]
    for i, (loader, result) in enumerate(loaders):
        monkeypatch.setattr(ys, loader, fail if i == missing else lambda result=result, **kwargs: result)
    page = ys.section(*ys.load_all(), JGB)
    assert f"Unavailable today: {name}." in page
    assert f"<b>{name}" not in page
    for other in {"US", "UK", "Japan"} - {name}:
        assert f"<b>{other}" in page


def test_no_source_means_no_section():
    assert ys.section(None, None, None, None) == ""


def test_split_command(monkeypatch, capsys):
    monkeypatch.setattr(ys, "load_all", lambda **kwargs: (US, None, AUCTION))
    assert cli.main(["split", "--start", "2025-01-02", "--end", "2026-01-04"]) == 0
    out = capsys.readouterr().out
    assert "US 10-year  2025-01-02 to 2026-01-02  yield  +50bp  real  +40bp" in out
    assert "UK: unavailable" in out and "1.000% (auction on 2026-01-05)" in out
