"""Round-3 screenshots of the built site: python scripts/shoot_round3.py [base_url] (run `npm run preview` first)."""
import sys, pathlib
from playwright.sync_api import sync_playwright

BASE = sys.argv[1] if len(sys.argv) > 1 else "http://localhost:4173/"
OUT = pathlib.Path(__file__).resolve().parent.parent / "screenshots"
VIEWS = [("1920", 1920, 1080), ("1366", 1366, 768), ("390", 390, 844)]
SECTIONS = ["explore", "console", "bench", "sources", "session"]

with sync_playwright() as p:
    b = p.chromium.launch()
    for name, w, h in VIEWS:
        ctx = b.new_context(viewport={"width": w, "height": h}, device_scale_factor=1 if w > 500 else 2)
        pg = ctx.new_page()
        errors, failed = [], []
        pg.on("pageerror", lambda e: errors.append(str(e)))
        pg.on("console", lambda m: errors.append(m.text) if m.type == "error" else None)
        pg.on("requestfailed", lambda r: failed.append(f"{r.url} {r.failure}"))
        pg.goto(BASE, wait_until="networkidle")
        pg.wait_for_selector(".agent-says")
        pg.wait_for_timeout(1200)
        pg.screenshot(path=str(OUT / f"round3_{name}_hero.png"))
        for s in SECTIONS:
            pg.evaluate(f"document.getElementById('{s}').scrollIntoView()")
            pg.wait_for_timeout(700)
            pg.screenshot(path=str(OUT / f"round3_{name}_{s}.png"))
        sw = pg.evaluate("document.documentElement.scrollWidth")
        print(name, "scrollWidth", sw, "errors", errors, "failed", failed)
        ctx.close()
    b.close()
