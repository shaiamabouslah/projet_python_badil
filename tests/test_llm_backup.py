import httpx
import pytest
from groq import RateLimitError

from badil import llm


def rate_limit(kind: str) -> RateLimitError:
    response = httpx.Response(429, request=httpx.Request("POST", "https://api.groq.com"))
    return RateLimitError(f"Rate limit reached on tokens per {kind}", response=response, body=None)


@pytest.fixture
def calls(monkeypatch):
    seen = []
    monkeypatch.setattr(llm, "_main_exhausted_until", 0.0)
    monkeypatch.setattr(llm, "use_backup", True)

    def fake(system_prompt, user_prompt, json_mode, model, temperature):
        seen.append(model)
        if model == llm.MODEL and fake.error:
            raise fake.error
        return model

    fake.error = None
    monkeypatch.setattr(llm, "complete", fake)
    return seen, fake


def test_daily_limit_switches_to_the_backup_and_stays_there(calls):
    seen, fake = calls
    fake.error = rate_limit("day (TPD)")
    assert llm.ask("s", "u") == llm.BACKUP_MODEL
    assert llm.ask("s", "u") == llm.BACKUP_MODEL
    assert seen == [llm.MODEL, llm.BACKUP_MODEL, llm.BACKUP_MODEL]


def test_minute_limit_and_disabled_backup_raise(calls, monkeypatch):
    _, fake = calls
    fake.error = rate_limit("minute (TPM)")
    with pytest.raises(RateLimitError):
        llm.ask("s", "u")
    fake.error = rate_limit("day (TPD)")
    monkeypatch.setattr(llm, "use_backup", False)
    with pytest.raises(RateLimitError):
        llm.ask("s", "u")
