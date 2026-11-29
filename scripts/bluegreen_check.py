"""Blue-Green screens: ladder and freshwater card on results, brackish toggle, pond card, PDF line, desk stress test
and pond-bund plan, nutrition comparison. Run: python scripts/bluegreen_check.py <url> <admin user> <password> <out dir>"""
import os
import sys
from playwright.sync_api import sync_playwright

U, USER, PW, OUT = sys.argv[1:5]
errs = []
flat = lambda x, n=300: " ".join(x.split())[:n]
with sync_playwright() as p:
    b = p.chromium.launch(channel="chrome", headless=True)
    pg = b.new_context(viewport={"width": 390, "height": 844}, accept_downloads=True).new_page()
    pg.on("pageerror", lambda e: errs.append(str(e))); pg.on("console", lambda m: m.type == "error" and errs.append(m.text))
    pg.goto(U + "/#advice", wait_until="networkidle"); pg.evaluate("localStorage.setItem('ss_lang','en')"); pg.reload(wait_until="networkidle")
    pg.click(".vbox .vb-acts .btn-o.btn-s")
    pg.select_option("#f-state", "AP"); pg.select_option("#f-district", "krishna"); pg.select_option("#f-season", "kharif")
    pg.click(".cropb[data-id=rice]"); pg.click(".salt-opts .cropb[data-id=yes]"); pg.check("#f-brackish"); pg.fill("#f-wec", "4")
    pg.click(".lb-form .rowacts .btn-p"); pg.wait_for_selector(".best .crop", timeout=30000); pg.wait_for_timeout(2500)
    print("ZONE active:", pg.inner_text(".lz.on b"), "|", pg.inner_text(".zone-line"))
    pg.locator("#salt-try").fill("10"); pg.dispatch_event("#salt-try", "input")
    print("ZONE at 10:", pg.inner_text(".lz.on b"), "|", pg.inner_text(".zone-line"))
    print("SALT card:", flat(pg.inner_text(".saltcard"), 200))
    print("FRESHWATER:", flat(pg.inner_text(".fwcard")))
    print("POND:", flat(pg.inner_text(".pondcard"), 200) if pg.locator(".pondcard").count() else "none")
    pg.locator(".fwcard").screenshot(path=os.path.join(OUT, "bg_fw.png"))
    with pg.expect_download() as dl:
        pg.click(".top-pdf")
    path = os.path.join(OUT, "bg_advice.pdf"); dl.value.save_as(path)
    from pypdf import PdfReader
    open(os.path.join(OUT, "bg_advice.jpg"), "wb").write(list(PdfReader(path).pages[0].images)[0].data)
    op = b.new_context(viewport={"width": 1366, "height": 900}).new_page()
    op.on("pageerror", lambda e: errs.append(str(e))); op.on("console", lambda m: m.type == "error" and errs.append(m.text))
    op.goto(U + "/#login", wait_until="networkidle"); op.fill("#l-user", USER); op.fill("#l-pass", PW); op.click("form button[type=submit]"); op.wait_for_timeout(1200)
    op.goto(U + "/#desk"); op.wait_for_selector(".dsum .drec", timeout=30000); op.wait_for_timeout(1500)
    op.click("text=Cyclone salt surge (+2.5 dS/m)"); op.wait_for_selector(".dsum .tbl table", timeout=30000); op.wait_for_timeout(500)
    print("STRESS:", flat(op.locator(".dsum section.panel").last.inner_text(), 400))
    op.select_option("#d-dist", "kachchh"); op.wait_for_timeout(4000)
    op.locator("#bg-plan").scroll_into_view_if_needed(); op.wait_for_timeout(2500)
    print("BLUE-GREEN PLAN:", flat(op.inner_text("#bg-plan"), 600))
    op.locator("#bg-plan").screenshot(path=os.path.join(OUT, "bg_plan.png"))
    op.goto(U + "/#nutrition"); op.wait_for_timeout(4000)
    print("NUTRITION:", flat(op.locator(".panel").first.inner_text(), 500))
    b.close()
print("JS ERRORS:", errs or "none")
