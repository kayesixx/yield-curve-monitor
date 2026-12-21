import pytest


@pytest.fixture(autouse=True)
def prohibit_network(monkeypatch):
    def fail(*args, **kwargs):
        raise AssertionError("Network access is not allowed in tests")

    monkeypatch.setattr("ycm.preview._get", fail)
    monkeypatch.setattr("ycm.data._download", fail)
    monkeypatch.setattr("ycm.japan._download", fail)
