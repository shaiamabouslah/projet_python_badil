import os
import time

from dotenv import load_dotenv
from groq import Groq, RateLimitError

MODEL = "openai/gpt-oss-120b"
BACKUP_MODEL = "openai/gpt-oss-20b"
TIMEOUT_SECONDS = 20
MAX_RETRIES = 2
BACKUP_SECONDS = 600

_client = None
_main_exhausted_until = 0.0
use_backup = True


def get_client() -> Groq:
    global _client
    if _client is None:
        load_dotenv()
        _client = Groq(api_key=os.environ["GROQ_API_KEY"], timeout=TIMEOUT_SECONDS, max_retries=MAX_RETRIES)
    return _client


def daily_limit(error: Exception) -> bool:
    return isinstance(error, RateLimitError) and ("(TPD)" in str(error) or "(RPD)" in str(error))


def complete(system_prompt: str, user_prompt: str, json_mode: bool, model: str, temperature: float) -> str:
    options = {"reasoning_effort": "low"} if model.startswith("openai/gpt-oss") else {}
    response = get_client().chat.completions.create(
        model=model,
        messages=[
            {"role": "system", "content": system_prompt},
            {"role": "user", "content": user_prompt},
        ],
        temperature=temperature,
        response_format={"type": "json_object"} if json_mode else None,
        **options,
    )
    return response.choices[0].message.content.strip()


def ask(system_prompt: str, user_prompt: str, json_mode: bool = False, model: str = MODEL,
        temperature: float = 0.2) -> str:
    global _main_exhausted_until
    backup = use_backup and model == MODEL
    if backup and time.time() < _main_exhausted_until:
        return complete(system_prompt, user_prompt, json_mode, BACKUP_MODEL, temperature)
    try:
        return complete(system_prompt, user_prompt, json_mode, model, temperature)
    except RateLimitError as error:
        if not (backup and daily_limit(error)):
            raise
        _main_exhausted_until = time.time() + BACKUP_SECONDS
        return complete(system_prompt, user_prompt, json_mode, BACKUP_MODEL, temperature)
