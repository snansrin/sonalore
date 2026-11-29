#!/bin/sh
set -eu
cd "$(dirname "$0")"
for p in python3.12 python3.11 python3.10 python3; do
  if command -v "$p" >/dev/null 2>&1 && "$p" -c 'import sys,tkinter,venv; assert (3,10) <= sys.version_info[:2] <= (3,12)' 2>/dev/null; then
    exec "$p" bootstrap.py "$@"
  fi
done
echo "Python 3.10-3.12, Tk ve venv gerekli." >&2
exit 1
