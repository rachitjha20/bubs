"""Stands in for probe.js in tests: prints a probe result for a page with known problems (no browser)."""
import json
import sys

if "--missing" in sys.argv:
    print(json.dumps({"error": "playwright_missing", "message": "Node can't load Playwright here (npm i -D playwright)"}))
    sys.exit(3)
url, out = sys.argv[1], sys.argv[2]
w375 = {"width": 375, "touch": True, "coarse": True, "status": 200, "scrollWidth": 724,
        "overflow": [{"sel": "#menu > table.menu", "right": 724}],
        "contrast": [{"sel": "#visit > p.faint", "text": "Shop 4", "ratio": 1.92, "need": 4.5, "size": 16}],
        "contrastFailures": 1, "textsChecked": 20, "smallTargets": [{"sel": "button.tiny", "w": 42, "h": 20}],
        "unlabelled": ["form > input"], "noAlt": [], "consoleErrors": [], "failedRequests": [],
        "screenshots": {"fold": f"{out}/probe-375.png", "full": f"{out}/probe-375-full.png"}}
w1440 = {"width": 1440, "touch": False, "status": 200, "scrollWidth": 1440, "overflow": [], "contrast": [],
         "contrastFailures": 0, "textsChecked": 20, "smallTargets": [], "unlabelled": [], "noAlt": [],
         "consoleErrors": [], "failedRequests": [],
         "screenshots": {"fold": f"{out}/probe-1440.png", "full": f"{out}/probe-1440-full.png"}}
print(json.dumps({"url": url, "widths": [w375, w1440]}))
