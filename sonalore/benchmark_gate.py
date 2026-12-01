"""Process-local exclusion for desktop benchmark workers, including cleanup."""
import threading

_gate=threading.Lock()


def benchmark_busy():
    return _gate.locked()


def start_benchmark(target,*,args=(),kwargs=None):
    """Start one benchmark or return None; release only when the worker exits."""
    if not _gate.acquire(blocking=False):
        return None
    def run():
        try:
            target(*args,**(kwargs or {}))
        finally:
            _gate.release()
    try:
        thread=threading.Thread(target=run,daemon=True)
        thread.start()
        return thread
    except BaseException:
        _gate.release()
        raise
