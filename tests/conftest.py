import pytest

from badil.api import writer


@pytest.fixture(autouse=True)
def no_llm_writer(monkeypatch):
    def offline(*args, **kwargs):
        raise RuntimeError("no network in tests")
    monkeypatch.setattr(writer, "ask", offline)
