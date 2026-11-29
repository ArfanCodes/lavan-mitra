"""Food security panel check (Nutrition page): Strategy A vs B, share slider, phone and desktop.
Run: python scripts/food_check.py <url> <user> <password> <out dir>"""
import os
import sys
from playwright.sync_api import sync_playwright

sys.stdout.reconfigure(encoding="utf-8")
U, USER, PW, OUT = sys.argv[1:5]
errs = []
with sync_playwright() as p:
    b = p.chromium.launch(channel="chrome", headless=True)
    for w, hgt in [(1280, 900), (390, 844)]:
        pg = b.new_context(viewport={"width": w, "height": hgt}).new_page()
        pg.on("pageerror", lambda e: errs.append(str(e))); pg.on("console", lambda m: m.type == "error" and errs.append(m.text))
        pg.goto(U + "/#login"); pg.wait_for_selector("input[type=password]")
        pg.fill("input[autocomplete=username], #l-user", USER); pg.fill("input[type=password]", PW); pg.keyboard.press("Enter")
        pg.wait_for_timeout(2500)
        pg.goto(U + "/#nutrition"); pg.wait_for_selector("#food-strat .ptable", timeout=30000)
        print(f"[{w}]", " ".join(pg.inner_text("#food-strat").split())[:700])
        pg.fill("#fs-share", "30"); pg.dispatch_event("#fs-share", "change"); pg.wait_for_timeout(2500)
        print("  after 30%:", " ".join(pg.inner_text("#food-strat thead").split()))
        print("  wider than screen:", pg.evaluate("document.documentElement.scrollWidth > window.innerWidth"))
        pg.locator("#food-strat").screenshot(path=os.path.join(OUT, f"food_{w}.png"))
    b.close()
print("JS ERRORS:", errs or "none")
