import sys
from playwright.sync_api import sync_playwright
U = "https://saltsense-advisory.azurewebsites.net"; OUT = sys.argv[1]
pw = dict(l.split("\t")[:2] for l in open("DEMO_ACCOUNTS.local.txt", encoding="utf-8").read().splitlines()[4:] if "\t" in l)
errs = []
with sync_playwright() as p:
    b = p.chromium.launch(channel="chrome", headless=True)
    d = b.new_context(viewport={"width": 1366, "height": 900}).new_page()
    d.on("pageerror", lambda e: errs.append(str(e))); d.on("console", lambda m: m.type == "error" and errs.append(m.text))
    d.goto(U + "/#login"); d.fill("#l-user", "planner"); d.fill("#l-pass", pw["planner"]); d.click("form button[type=submit]")
    d.wait_for_timeout(6000); d.screenshot(path=f"{OUT}/r_india.png", full_page=True)
    d.click("text=Andhra Pradesh >> nth=0"); d.wait_for_timeout(5000); d.screenshot(path=f"{OUT}/r_state.png", full_page=True)
    d.click("button.q-item >> nth=0"); d.wait_for_timeout(6000); d.screenshot(path=f"{OUT}/r_district.png", full_page=True)
    d.click("text=Inspect a village from satellite"); d.wait_for_timeout(5000)
    d.mouse.click(700, 600); d.wait_for_timeout(1500); d.screenshot(path=f"{OUT}/r_village.png")
    print(" ".join(d.inner_text("#view").split())[:200])
    b.close()
print("JS ERRORS:", errs or "none")
