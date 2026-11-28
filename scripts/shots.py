"""Screenshots of the live portal for design review (headless Chrome)."""
import sys, time
from playwright.sync_api import sync_playwright
U = "https://saltsense-advisory.azurewebsites.net"
OUT = sys.argv[1]
with sync_playwright() as p:
    b = p.chromium.launch(channel="chrome", headless=True)
    for name, vp in [("desk", {"width": 1366, "height": 900}), ("phone", {"width": 390, "height": 844})]:
        pg = b.new_context(viewport=vp, device_scale_factor=1).new_page()
        t = time.time(); pg.goto(U + "/#home", wait_until="networkidle"); print(name, "home load", round(time.time() - t, 2), "s")
        pg.screenshot(path=f"{OUT}/{name}_home.png", full_page=True)
        pg.goto(U + "/#advice"); pg.reload(wait_until="networkidle"); pg.click("button.lang[lang=en]"); pg.wait_for_selector("#f-district")
        pg.screenshot(path=f"{OUT}/{name}_step2.png", full_page=True)
        pg.click(".rowacts .btn-p"); pg.click(".rowacts .btn-p"); pg.wait_for_selector(".best .crop", timeout=20000)
        pg.screenshot(path=f"{OUT}/{name}_advice.png", full_page=True)
    b.close()
