import sys
from playwright.sync_api import sync_playwright
U = "https://saltsense-advisory.azurewebsites.net"; OUT = sys.argv[1]
pw = dict(l.split("\t")[:2] for l in open("DEMO_ACCOUNTS.local.txt", encoding="utf-8").read().splitlines()[4:] if "\t" in l)
errs = []
with sync_playwright() as p:
    b = p.chromium.launch(channel="chrome", headless=True)
    pg = b.new_context(viewport={"width": 390, "height": 844}).new_page()
    pg.on("pageerror", lambda e: errs.append(str(e))); pg.on("console", lambda m: m.type == "error" and errs.append(m.text))
    pg.goto(U + "/#advice", wait_until="networkidle"); pg.reload(wait_until="networkidle")
    pg.screenshot(path=f"{OUT}/p_step1.png")
    pg.click("button.lang[lang=en]"); pg.click(".rowacts .btn-p")
    pg.click("text=See your area from satellite"); pg.wait_for_timeout(4000)
    pg.screenshot(path=f"{OUT}/p_step3_sat.png", full_page=True)
    pg.click(".backbar button"); pg.wait_for_selector("#f-district"); print("back from step 3 -> step 2 OK")
    d = b.new_context(viewport={"width": 1366, "height": 900}).new_page()
    d.on("pageerror", lambda e: errs.append(str(e))); d.on("console", lambda m: m.type == "error" and errs.append(m.text))
    d.goto(U + "/#login"); d.fill("#l-user", "planner"); d.fill("#l-pass", pw["planner"]); d.click("form button[type=submit]")
    d.wait_for_timeout(5000); d.screenshot(path=f"{OUT}/d_planner.png")
    d.goto(U + "/#desk"); d.wait_for_timeout(6000); d.screenshot(path=f"{OUT}/d_desk.png")
    b.close()
print("JS ERRORS:", errs or "none")
