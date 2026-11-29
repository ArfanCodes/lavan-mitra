"""End-to-end check of the live portal in the installed Chrome (headless). Prints page text and any JS errors."""
import sys
from playwright.sync_api import sync_playwright

U = sys.argv[1] if len(sys.argv) > 1 else "https://saltsense-advisory.azurewebsites.net"
pw = {k: v for k, v in (l.split("	")[:2] for l in open("DEMO_ACCOUNTS.local.txt", encoding="utf-8").read().splitlines() if "	" in l) if k != "username"}
errors = []

def text(page, n=220):
    page.wait_for_timeout(1500)
    return " ".join(page.inner_text("#view").split())[:n]

with sync_playwright() as p:
    b = p.chromium.launch(channel="chrome", headless=True)
    ctx = b.new_context(viewport={"width": 390, "height": 844})
    page = ctx.new_page()
    page.on("pageerror", lambda e: errors.append(f"pageerror {page.url}: {e}"))
    page.on("console", lambda m: m.type == "error" and errors.append(f"console {page.url}: {m.text}"))
    # Farmer flow in Telugu
    page.goto(U + "/#advice"); page.evaluate("localStorage.setItem('ss_lang','te')"); page.reload(wait_until="networkidle")
    page.click(".vbox .lb-form .rowacts .btn-o"); page.wait_for_selector("#f-district")
    page.select_option("#f-state", "AP"); page.select_option("#f-district", "krishna"); page.select_option("#f-season", "kharif")
    page.click(".cropb[data-id=rice]"); page.click(".salt-opts .cropb[data-id=yes]"); page.click(".lb-form .rowacts .btn-p")
    page.wait_for_selector(".best .crop", timeout=20000)
    print("FARMER te:", text(page))
    page.click("button.btn-o[aria-expanded]"); page.wait_for_timeout(2500)
    print("WHY te:", " ".join(page.inner_text(".why").split())[:200])
    # English, Sundarbans, rabi
    page.evaluate("localStorage.setItem('ss_lang','en')"); page.goto(U + "/#home"); page.goto(U + "/#advice"); page.reload(wait_until="networkidle")
    page.click(".vbox .lb-form .rowacts .btn-o"); page.wait_for_selector("#f-district")
    page.select_option("#f-state", "WB"); page.select_option("#f-district", "s24pgs"); page.select_option("#f-season", "rabi"); page.click(".cropb[data-id=rice]"); page.click(".salt-opts .cropb[data-id=unsure]"); page.click(".lb-form .rowacts .btn-p")
    page.wait_for_selector(".best .crop", timeout=20000); print("FARMER en s24 rabi:", text(page))
    for role, start in [("officer.krishna", "inbox"), ("planner", "planner"), ("nutrition", "nutrition"), ("admin", "admin")]:
        c2 = b.new_context(viewport={"width": 1280, "height": 900}); pg = c2.new_page()
        pg.on("pageerror", lambda e, r=role: errors.append(f"pageerror {r}: {e}"))
        pg.on("console", lambda m, r=role: m.type == "error" and errors.append(f"console {r}: {m.text}"))
        pg.goto(U + "/#login"); pg.fill("#l-user", role); pg.fill("#l-pass", pw[role]); pg.click("form button[type=submit]")
        pg.wait_for_timeout(3000); print(f"{role} -> #{start}:", text(pg))
        pages = {"officer.krishna": ["regions", "desk", "tools"], "planner": ["regions", "desk", "tools"], "nutrition": ["desk"], "admin": ["desk", "inbox", "tools", "planner", "nutrition"]}[role]
        for pgname in pages:
            pg.goto(U + "/#" + pgname); pg.wait_for_timeout(4500); print(f"   {role} #{pgname}:", text(pg, 160))
        c2.close()
    b.close()
print("JS ERRORS:", errors or "none")
