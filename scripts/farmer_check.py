from playwright.sync_api import sync_playwright
import sys
U = sys.argv[1] if len(sys.argv) > 1 else "https://saltsense-advisory.azurewebsites.net"; errs = []
with sync_playwright() as p:
    b = p.chromium.launch(channel="chrome", headless=True)
    ctx = b.new_context(viewport={"width": 390, "height": 844}, geolocation={"latitude": 17.70, "longitude": 83.25}, permissions=["geolocation"])
    pg = ctx.new_page()
    pg.on("pageerror", lambda e: errs.append(str(e))); pg.on("console", lambda m: m.type == "error" and errs.append(m.text))
    pg.goto(U + "/#advice", wait_until="networkidle"); pg.reload(wait_until="networkidle"); pg.click("button.lang[lang=en]")
    pg.click("text=Use my location"); pg.wait_for_timeout(2500)
    print("location ->", pg.input_value("#f-state"), pg.input_value("#f-district"))
    pg.select_option("#f-season", "kharif"); pg.click("button.cropb >> text=Cotton"); pg.click(".salt-opts .cropb[data-id=card]"); pg.fill("#f-soil", "3.5")
    pg.click(".card .rowacts .btn-p"); pg.wait_for_selector(".kv")
    print("confirm:", " ".join(pg.inner_text(".kv").split()))
    pg.click(".rowacts .btn-p >> nth=0"); pg.wait_for_selector(".best .crop", timeout=20000)
    print("best:", pg.inner_text(".best .crop"), "|", pg.inner_text(".best .money"))
    pg.select_option("#f-pick", "mustard"); pg.wait_for_timeout(1500)
    print("check mustard:", " ".join(pg.inner_text("#f-pick + div").split())[:160])
    b.close()
print("JS ERRORS:", errs or "none")
