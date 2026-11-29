"""Local-only progress and cooperative cancellation between safe stages."""
import os
from pathlib import Path


def check_cancel():
    cancel = os.environ.get('SONALORE_CANCEL_FILE')
    if cancel and Path(cancel).exists():
        raise KeyboardInterrupt('İptal istendi')


def stage(message, percent=None):
    check_cancel()
    if os.environ.get('SONALORE_PROGRESS') == '1':
        print(f'@progress {"?" if percent is None else percent} {message}', flush=True)


def wait_for_response(operation):
    """Wait cooperatively for read-only network I/O in a disposable CLI worker.

    The callable must not publish reports, mutate application state or write
    caches. Only the caller consumes its result. Cancellation exits the CLI,
    which closes its sockets; it does not terminate the shared model server.
    """
    check_cancel()
    if not os.environ.get('SONALORE_CANCEL_FILE'):
        return operation()
    import queue
    import threading
    result=queue.Queue(maxsize=1)
    def read():
        try:
            result.put((True,operation()))
        except BaseException as exc:
            result.put((False,exc))
    threading.Thread(target=read,daemon=True,name='sonalore-local-response').start()
    while True:
        check_cancel()
        try:
            ok,value=result.get(timeout=.1)
        except queue.Empty:
            continue
        check_cancel()
        if ok:
            return value
        raise value
