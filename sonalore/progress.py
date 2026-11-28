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
