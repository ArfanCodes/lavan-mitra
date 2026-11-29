"""Cropping strategy check: pick a strategy on the hand form, see the plan card, at phone and desktop width.
Run: python scripts/strategy_check.py <url> <out dir>"""
import os
import sys
from playwright.sync_api import sync_playwright

U, OUT = sys.argv[1], sys.argv[2]
errs = []
sys.stdout.reconfigure(encoding="utf-8")


def run(pg, district, state, season, salt, strategy, rotation, shot):
    pg.goto(U + "/#advice"); pg.evaluate("localStorage.setItem('ss_lang','en')"); pg.reload(wait_until="networkidle")
    pg.click(".vbox .vb-acts .btn-o.btn-s")
    pg.select_option("#f-state", state); pg.select_option("#f-district", district); pg.select_option("#f-season", season)
    pg.click(".lb-form .cropb[data-id=rice]" if season == "kharif" else ".lb-form .cropb[data-id=wheat]")
    pg.click(f".salt-opts .cropb[data-id={salt}]")
    pg.click(f".strat-opts .cropb[data-id={strategy}]")
    if rotation:
        pg.check("#hf-rot")
    pg.click(".lb-form .rowacts .btn-p")
    pg.wait_for_selector(".plancard .ptable, .plancard .disc", timeout=30000)
    pg.wait_for_timeout(1200)
    order = pg.evaluate("Array.from(document.querySelector('.cropsec').parentElement.children).map(e => e.className.split(' ').pop()).join(' > ')")
    print(f"  order: {order}")
    print("  plan:", " ".join(pg.inner_text(".plancard").split())[:600])
    print("  wider than screen:", pg.evaluate("document.documentElement.scrollWidth > window.innerWidth"))
    pg.locator(".plancard").screenshot(path=os.path.join(OUT, shot))


with sync_playwright() as p:
    b = p.chromium.launch(channel="chrome", headless=True)
    for w, hgt in [(390, 844), (1280, 900)]:
        pg = b.new_context(viewport={"width": w, "height": hgt}).new_page()
        pg.on("pageerror", lambda e: errs.append(str(e))); pg.on("console", lambda m: m.type == "error" and errs.append(m.text))
        print(f"[{w}] kachchh rabi, mix + rotation"); run(pg, "kachchh", "GJ", "rabi", "no", "multi", True, f"plan_{w}_mix.png")
        if w == 390:
            print(f"[{w}] nellore kharif, mix (none tested)"); run(pg, "nellore", "AP", "kharif", "no", "multi", False, f"plan_{w}_none.png")
            print(f"[{w}] krishna kharif, one crop"); run(pg, "krishna", "AP", "kharif", "yes", "single", False, f"plan_{w}_single.png")
    b.close()
print("JS ERRORS:", errs or "none")
