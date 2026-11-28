import sys
from playwright.sync_api import sync_playwright
U = "https://saltsense-advisory.azurewebsites.net"; OUT = sys.argv[1]; errs = []
pw = dict(l.split("\t")[:2] for l in open("DEMO_ACCOUNTS.local.txt", encoding="utf-8").read().splitlines()[4:] if "\t" in l)
with sync_playwright() as p:
    b = p.chromium.launch(channel="chrome", headless=True)
    for name, vp in [("d", {"width": 1366, "height": 900}), ("p", {"width": 390, "height": 844})]:
        pg = b.new_context(viewport=vp).new_page()
        pg.on("pageerror", lambda e: errs.append(str(e))); pg.on("console", lambda m: m.type == "error" and errs.append(m.text))
        pg.goto(U + "/#home", wait_until="networkidle"); pg.wait_for_timeout(1500)
        pg.screenshot(path=f"{OUT}/{name}_home2.png", full_page=True)
        pg.goto(U + "/#advice"); pg.reload(wait_until="networkidle"); pg.click("button.lang[lang=en]"); pg.wait_for_selector("#f-state")
        pg.screenshot(path=f"{OUT}/{name}_land.png", full_page=True)
        if name == "d":
            pg.goto(U + "/#login"); pg.fill("#l-user", "officer.krishna"); pg.fill("#l-pass", pw["officer.krishna"]); pg.click("form button[type=submit]")
            pg.wait_for_timeout(3500); pg.screenshot(path=f"{OUT}/d_officer.png")
        else:
            pg.click("#navtoggle"); pg.wait_for_timeout(400); pg.screenshot(path=f"{OUT}/p_menu.png")
    b.close()
print("JS ERRORS:", errs or "none")
