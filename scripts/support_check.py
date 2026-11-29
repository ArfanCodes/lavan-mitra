"""Farmer Support page check: answers change the matches, tabs, save and track, phone and desktop.
Run: python scripts/support_check.py <url> <out dir>"""
import os
import sys
from playwright.sync_api import sync_playwright

sys.stdout.reconfigure(encoding="utf-8")
U, OUT = sys.argv[1], sys.argv[2]
errs = []
with sync_playwright() as p:
    b = p.chromium.launch(channel="chrome", headless=True)
    for w, hgt in [(390, 844), (1280, 900)]:
        pg = b.new_context(viewport={"width": w, "height": hgt}).new_page()
        pg.on("pageerror", lambda e: errs.append(str(e))); pg.on("console", lambda m: m.type == "error" and errs.append(m.text))
        pg.goto(U + "/#home"); pg.evaluate("localStorage.clear(); localStorage.setItem('ss_lang','en')")
        pg.goto(U + "/#support"); pg.wait_for_selector(".sp-card", timeout=30000)
        pg.select_option("#sp-d", "nagapattinam"); pg.wait_for_timeout(1200)
        stat = lambda: [(c.locator("h2").inner_text(), c.locator(".sp-st").inner_text()) for c in pg.locator(".sp-card").all()]
        print(f"[{w}] errs so far", len(errs)); print(f"[{w}] no answers:", stat())
        pg.click(".cropb[data-v=tenant]"); pg.wait_for_timeout(1000)
        pg.locator("#sp-income_tax-l + .crops .cropb[data-v=false]").click(); pg.wait_for_timeout(800)
        pg.locator("#sp-govt_job-l + .crops .cropb[data-v=false]").click(); pg.wait_for_timeout(1200)
        print("  errs", len(errs)); print("  tenant, no tax, no govt:", stat())
        pg.locator(".sp-card").first.locator(".sp-track .btn").click(); pg.wait_for_timeout(300)
        print("  saved:", pg.inner_text(".sp-mine") if pg.locator(".sp-mine").count() else "none")
        pg.locator(".sp-tabs button").nth(1).click(); pg.wait_for_timeout(600)
        print("  NGO tab:", [c.locator("h2").inner_text() for c in pg.locator(".sp-card").all()])
        pg.locator(".sp-tabs button").nth(2).click(); pg.wait_for_timeout(600)
        print("  Training tab:", [c.locator("h2").inner_text() for c in pg.locator(".sp-card").all()])
        print("  errs", len(errs)); print("  wider than screen:", pg.evaluate("document.documentElement.scrollWidth > window.innerWidth"))
        pg.locator(".sp-tabs button").nth(0).click(); pg.wait_for_timeout(600)
        pg.screenshot(path=os.path.join(OUT, f"support_{w}.png"), full_page=True)
    b.close()
print("JS ERRORS:", (str(len(errs)) + " e.g. " + errs[0]) if errs else "none")
