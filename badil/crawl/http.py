import threading
import time

import requests

USER_AGENT = "BadilBot/0.1 (student project, non-commercial)"
_local = threading.local()


def session() -> requests.Session:
    if not hasattr(_local, "session"):
        _local.session = requests.Session()
        _local.session.headers["User-Agent"] = USER_AGENT
    return _local.session


def get(url: str, delay: float = 1.0, retries: int = 4) -> requests.Response:
    last_error = None
    for attempt in range(retries + 1):
        try:
            response = session().get(url, timeout=15)
            response.raise_for_status()
            time.sleep(delay)
            return response
        except requests.exceptions.RequestException as error:
            last_error = error
            time.sleep(delay * 2 ** attempt)
    raise last_error
