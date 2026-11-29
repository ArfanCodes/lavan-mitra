"""Analysis desk and Planner tab check: every tab opens, shows its content, no errors, phone and desktop.
Run: python scripts/staff_tabs_check.py <url> <user> <password> <out dir>"""
import os
import sys
from playwright.sync_api import sync_playwright

sys.stdout.reconfigure(encoding="utf-8")
U, USER, PW, OUT = sys.argv[1:5]
errs = []
with sync_playwright() as p:
    b = p.chromium.launch(channel="chrome", headless=True)
    for w, hgt in [(1366, 768), (390, 844)]:
        pg = b.new_context(viewport={"width": w, "height": hgt}).new_page()
        pg.on("pageerror", lambda e: errs.append(str(e))); pg.on("console", lambda m: m.type == "error" and errs.append(m.text))
        pg.goto(U + "/#login"); pg.wait_for_selector("#l-user")
        pg.fill("#l-user", USER); pg.fill("input[type=password]", PW); pg.keyboard.press("Enter"); pg.wait_for_timeout(2500)
        for route, wait in (("desk", ".dsum .drecs"), ("planner", "#map")):
            pg.goto(U + "/#" + route); pg.wait_for_selector(".dk-tabs button", timeout=30000); pg.wait_for_selector(wait, timeout=30000); pg.wait_for_timeout(1500)
            n = pg.locator(".dk-tabs button").count()
            for i in range(n):
                btn = pg.locator(".dk-tabs button").nth(i); name = btn.inner_text(); btn.click(); pg.wait_for_timeout(2200)
                vis = pg.locator(".dk-sec:not([hidden])")
                heads = [x.inner_text() for x in vis.locator("h3").all()][:5]
                height = pg.evaluate("Math.round(document.documentElement.scrollHeight)")
                print(f"[{w}] {route} / {name}: panels {heads} | page height {height}")
                if i == 0:
                    pg.screenshot(path=os.path.join(OUT, f"{route}_{w}.png"))
            print(f"[{w}] {route} wider than screen:", pg.evaluate("document.documentElement.scrollWidth > window.innerWidth"))
    b.close()
print("JS ERRORS:", (str(len(errs)) + " e.g. " + errs[0]) if errs else "none")
