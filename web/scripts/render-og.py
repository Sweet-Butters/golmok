"""Render the social and thumbnail images from scripts/og/template.html with Playwright (Chromium).

    python scripts/render-og.py

Writes web/public/og.png (1200x630, og:image / twitter:image), web/public/thumbnail_1280x720.png (YouTube, Devpost)
Rendered at device scale 1 so the files have the exact pixel size; text is HTML, so it stays crisp.
"""
import pathlib
from playwright.sync_api import sync_playwright

HERE = pathlib.Path(__file__).resolve().parent
PUBLIC = HERE.parent / "public"
SIZES = [("og.png", 1200, 630), ("thumbnail_1280x720.png", 1280, 720), ("thumbnail_3x2.png", 1200, 800)]

with sync_playwright() as p:
    b = p.chromium.launch()
    for name, w, h in SIZES:
        pg = b.new_page(viewport={"width": w, "height": h}, device_scale_factor=1)
        pg.goto((HERE / "og" / "template.html").as_uri())
        pg.wait_for_selector("body[data-ready='1']")
        pg.wait_for_timeout(200)
        pg.screenshot(path=str(PUBLIC / name))
        print(name, w, h)
        pg.close()
    b.close()
