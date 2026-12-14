import sys

from .cli import main

# Role names carry emoji; a Windows console or pipe may default to a legacy code page that can't print them.
for stream in (sys.stdout, sys.stderr):
    if hasattr(stream, "reconfigure") and (stream.encoding or "").lower().replace("-", "") != "utf8":
        stream.reconfigure(encoding="utf-8", errors="replace")

sys.exit(main())
