"""Record a ~25 s demo video of the built site: python scripts/record_demo.py [base_url] [out_dir]
Tonight answer -> path lights up -> receipt -> console walk chain. Writes a .webm (Playwright video)."""
import sys, pathlib, shutil
from playwright.sync_api import sync_playwright

BASE = sys.argv[1] if len(sys.argv) > 1 else "http://localhost:4173/"
OUT = pathlib.Path(sys.argv[2] if len(sys.argv) > 2 else pathlib.Path(__file__).resolve().parent.parent / "screenshots")
tmp = OUT / "_video_tmp"
W, H = 1366, 768
with sync_playwright() as p:
    b = p.chromium.launch()
    ctx = b.new_context(viewport={"width": W, "height": H}, record_video_dir=str(tmp), record_video_size={"width": W, "height": H})
    pg = ctx.new_page()
    pg.goto(BASE, wait_until="networkidle")
    pg.wait_for_timeout(2500)                       # hero: the agent's answer card
    pg.click(".as-see")                              # follow the path in the graph
    pg.wait_for_timeout(2200)
    pg.click(".answer[data-rank='2']"); pg.wait_for_timeout(1500)
    pg.click(".answer[data-rank='1']"); pg.wait_for_timeout(2500)   # path lights up, receipts update
    pg.evaluate("document.querySelector('.receipts').scrollIntoView({behavior:'smooth', block:'center'})")
    pg.wait_for_timeout(2000)
    pg.hover(".rcpt-meta a"); pg.wait_for_timeout(1500)            # the government source link
    pg.evaluate("document.getElementById('console').scrollIntoView({behavior:'smooth'})")
    pg.wait_for_timeout(1500)
    pg.click(".cx-chip:has-text('4. Evening walk')")
    pg.wait_for_function("() => /in Relate WASM/.test(document.querySelector('.cx-status')?.textContent || '')", timeout=90000)
    pg.wait_for_timeout(1000)
    pg.evaluate("document.querySelector('.cx-status').scrollIntoView({behavior:'smooth', block:'start'})")
    pg.wait_for_timeout(4000)
    vid = pg.video.path()
    ctx.close(); b.close()
    dst = OUT / "round3_demo_1366.webm"
    shutil.move(vid, dst); shutil.rmtree(tmp, ignore_errors=True)
    print(dst)
