import json

from ycm import data


def test_api_json_becomes_cache_csv(tmp_path, monkeypatch):
    raw = json.dumps({"observations": [
        {"date": "2026-12-16", "value": "4.10"},
        {"date": "2026-12-17", "value": "."},
    ]}).encode()
    csv = data._api_to_csv("DGS10", raw)
    path = tmp_path / "DGS10.csv"
    path.write_bytes(csv)
    s = data._read(path, "DGS10")
    assert list(s.values) == [4.10]  # missing values (".") are dropped
    assert "dgs10" in csv[:200].decode().lower()


def test_api_key_from_env(monkeypatch, tmp_path):
    monkeypatch.setattr(data, "KEY_FILE", tmp_path / "none")
    monkeypatch.delenv("FRED_API_KEY", raising=False)
    assert data.api_key() is None
    monkeypatch.setenv("FRED_API_KEY", " abc ")
    assert data.api_key() == "abc"
