"""Render the social and thumbnail images from scripts/og/template.html with Playwright (Chromium).

    python scripts/render-og.py

Writes web/public/og.png (1200x630, og:image / twitter:image), web/public/thumbnail_1280x720.png (YouTube, Devpost),
and web/public/thumbnail_3x2.png (1200x800, Devpost gallery).
Rendered at device scale 1 so the files have the exact pixel size; text is HTML, so it stays crisp.
"""
import pathlib
import sys
from playwright.sync_api import sync_playwright

HERE = pathlib.Path(__file__).resolve().parent
PUBLIC = pathlib.Path(sys.argv[1]).resolve() if len(sys.argv) > 1 else HERE.parent / "public"
PUBLIC.mkdir(parents=True, exist_ok=True)
SIZES = [("og.png", 1200, 630), ("thumbnail_1280x720.png", 1280, 720), ("thumbnail_3x2.png", 1200, 800)]

with sync_playwright() as p:
    b = p.chromium.launch()
    for name, w, h in SIZES:
        pg = b.new_page(viewport={"width": w, "height": h}, device_scale_factor=1)
        pg.goto((HERE / "og" / "template.html").as_uri())
        pg.wait_for_selector("body[data-ready='1']")
        pg.evaluate("document.fonts.ready")
        headline = pg.locator("h1").evaluate("""h => {
            const range = document.createRange();
            range.selectNodeContents(h);
            const lines = [...range.getClientRects()];
            const box = h.getBoundingClientRect();
            return {fits: lines.every(r => r.right <= box.right + 1),
                    fontSize: parseFloat(getComputedStyle(h).fontSize)};
        }""")
        assert headline["fits"], f"Headline overflows at {w}x{h}"
        if w == 1280:
            assert 64 <= headline["fontSize"] <= 80, headline
        pg.screenshot(path=str(PUBLIC / name))
        print(name, w, h)
        pg.close()
    b.close()
