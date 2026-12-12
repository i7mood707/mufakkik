"""Build the poster: inject charts into poster.src.html -> poster.html -> Mufakkik-poster.pdf (+ PNG previews)."""
import json, pathlib
from playwright.sync_api import sync_playwright
here = pathlib.Path(__file__).parent
charts = json.load(open(here / "assets/charts.json"))
html = (here / "poster.src.html").read_text().replace("{{A}}", charts["A"]).replace("{{B}}", charts["B"])
(here / "poster.html").write_text(html)
with sync_playwright() as p:
    b = p.chromium.launch(); pg = b.new_page(viewport={"width": 810, "height": 1440}, device_scale_factor=2)
    pg.goto((here / "poster.html").as_uri()); pg.wait_for_timeout(800)
    # overflow check: card bottoms must stay above the footer (1320)
    print(pg.evaluate("""[...document.querySelectorAll('.page')].map((p,i)=>{const b=p.querySelector('.body'); if(!b) return 'cover'; const r=b.getBoundingClientRect(), t=p.getBoundingClientRect(); return i+1+': body ends at '+Math.round(r.bottom-t.top)})"""))
    pg.pdf(path=str(here / "Mufakkik-poster.pdf"), width="810px", height="1440px", print_background=True)
    for i, el in enumerate(pg.query_selector_all(".page")):
        el.screenshot(path=f"/private/tmp/claude-501/s/680635016060/scratchpad/poster/out{i+1}.png")
    b.close()
