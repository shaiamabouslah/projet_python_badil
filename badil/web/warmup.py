import os
import threading

READY = threading.Event()
_started = threading.Lock()


def start() -> None:
    if not _started.acquire(blocking=False):
        return
    if os.environ.get("BADIL_WARM_UP", "1") != "1":
        READY.set()
        return

    def warm() -> None:
        try:
            from badil import service
            service.warm_up()
        except Exception as error:
            print(f"warm-up error: {error!r}", flush=True)
        finally:
            READY.set()

    threading.Thread(target=warm, daemon=True).start()
