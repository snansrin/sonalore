import sys

if len(sys.argv) == 1 or sys.argv[1] == "desktop":
    from .desktop import main
    raise SystemExit(main())
from .cli import main
raise SystemExit(main())
