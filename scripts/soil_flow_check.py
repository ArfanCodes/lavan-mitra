"""End-to-end soil test loop in Chrome: farmer card upload and request, officer visit and results (card and voice),
farmer sees results and uses them for advice. Run against a test server with test accounts:
python scripts/soil_flow_check.py <url> <officer user> <officer password> <officer speech wav>"""
import sys
from pathlib import Path
from playwright.sync_api import sync_playwright

U, USER, PW, WAV = sys.argv[1:5]
CARD = str(Path(__file__).resolve().parent / "fixtures" / "shc_sample.jpg")
errs = []
flat = lambda x, n=300: " ".join(x.split())[:n]


def wait_value(page, sel, secs=40):
    for _ in range(secs * 4):
        if page.input_value(sel):
            return
        page.wait_for_timeout(250)
    raise TimeoutError(sel)
with sync_playwright() as p:
    b = p.chromium.launch(channel="chrome", headless=True, args=["--use-fake-ui-for-media-stream", "--use-fake-device-for-media-stream",
                                                                 f"--use-file-for-fake-audio-capture={WAV}", "--autoplay-policy=no-user-gesture-required"])
    # Farmer: upload a card on the voice screen
    pg = b.new_context(viewport={"width": 390, "height": 844}, permissions=["microphone"]).new_page()
    pg.on("pageerror", lambda e: errs.append("farmer " + str(e))); pg.on("console", lambda m: m.type == "error" and errs.append("farmer " + m.text))
    pg.goto(U + "/#advice", wait_until="networkidle"); pg.evaluate("localStorage.setItem('ss_lang','en')"); pg.reload(wait_until="networkidle")
    with pg.expect_file_chooser() as fc:
        pg.click(".card-up")
    fc.value.set_files(CARD)
    pg.wait_for_selector(".soilvals", timeout=30000); pg.wait_for_timeout(1500)
    print("FARMER chat:", " || ".join(pg.locator(".msg").all_inner_texts()))
    print("FARMER details:", flat(pg.inner_text(".vdetails")), "| card:", flat(pg.inner_text(".soilvals")))
    # Fill the rest by hand and get advice, then request a soil test
    pg.click(".vbox .lb-form .rowacts .btn-o.btn-s")
    pg.select_option("#f-state", "AP"); pg.select_option("#f-district", "krishna"); pg.select_option("#f-season", "kharif")
    pg.click(".cropb[data-id=rice]")
    print("FARMER form salt answer:", pg.get_attribute(".salt-opts .cropb[data-id=card]", "aria-pressed"), "EC box:", pg.input_value("#f-soil"))
    pg.click(".lb-form .rowacts .btn-p"); pg.wait_for_selector(".best .crop", timeout=20000)
    print("FARMER advice salt:", flat(pg.inner_text(".saltcard"), 160))
    # A test-based answer does not offer a new test; start again with salt signs = yes
    pg.goto(U + "/#advice"); pg.evaluate("localStorage.setItem('ss_lang','en')"); pg.reload(wait_until="networkidle")
    pg.click(".vbox .lb-form .rowacts .btn-o.btn-s")
    pg.select_option("#f-state", "AP"); pg.select_option("#f-district", "krishna"); pg.select_option("#f-season", "kharif")
    pg.click(".cropb[data-id=rice]"); pg.click(".salt-opts .cropb[data-id=yes]"); pg.click(".lb-form .rowacts .btn-p"); pg.wait_for_selector(".reqcard", timeout=20000)
    pg.click(".reqcard .btn-p"); pg.fill("#st-village", "Pedana"); pg.fill("#st-phone", "9876512345"); pg.check("#st-consent")
    pg.click(".reqcard .stack .btn-p"); pg.wait_for_selector(".reqcard .ref")
    ref = pg.inner_text(".reqcard .ref"); print("FARMER request ref:", ref)
    print("FARMER wider than screen:", pg.evaluate("document.documentElement.scrollWidth > window.innerWidth"))

    # Officer
    op = b.new_context(viewport={"width": 1280, "height": 900}, permissions=["microphone"]).new_page()
    op.on("pageerror", lambda e: errs.append("officer " + str(e))); op.on("console", lambda m: m.type == "error" and errs.append("officer " + m.text))
    op.goto(U + "/#login", wait_until="networkidle"); op.fill("#l-user", USER); op.fill("#l-pass", PW); op.click("form button[type=submit]"); op.wait_for_timeout(1500)
    op.goto(U + "/#fieldwork"); op.wait_for_selector(".q-item")
    print("OFFICER tabs:", flat(op.inner_text(".tabs")))
    op.click(f".q-item:has-text('{ref}')"); op.wait_for_selector("#fv-date")
    op.click("text=Fix visit"); op.wait_for_timeout(1200); op.click(f".q-item:has-text('{ref}')")
    op.click("text=Soil sample taken, sent to lab"); op.wait_for_timeout(1200); op.click(f".q-item:has-text('{ref}')"); op.wait_for_selector("#r-ec")
    with op.expect_file_chooser() as fc:
        op.click("text=Upload card")
    fc.value.set_files(CARD)
    wait_value(op, "#r-ec")
    print("OFFICER after card:", {k: op.input_value("#r-" + k) for k in ("ec", "ph", "oc", "n", "k", "zn")}, "|", op.inner_text(".salt-live"))
    op.fill("#r-ec", ""); op.click("text=Speak results")
    wait_value(op, "#r-ec")
    print("OFFICER after speaking:", {k: op.input_value("#r-" + k) for k in ("ec", "ph", "esp", "oc")}, "|", op.inner_text(".salt-live"))
    op.fill("#r-note", "Apply gypsum before sowing. Grow CSR 27 rice.")
    op.click("text=Send results to farmer"); op.wait_for_timeout(1500)
    print("OFFICER tabs after:", flat(op.inner_text(".tabs")))

    # Farmer checks status and uses the results
    pg.goto(U + "/#status"); pg.wait_for_selector("#s-ref")
    print("FARMER status ref prefilled:", pg.input_value("#s-ref"))
    pg.fill("#s-last4", "2345"); pg.click("form button[type=submit]"); pg.wait_for_selector(".timeline")
    print("FARMER timeline:", flat(pg.inner_text(".timeline"), 400))
    print("FARMER results:", flat(pg.inner_text(".saltcard"), 300))
    pg.click("text=Use these results for crop advice"); pg.wait_for_selector(".best .crop", timeout=20000)
    print("FARMER advice from results:", flat(pg.inner_text(".saltcard"), 200))
    pg.screenshot(path=WAV.replace("officer.wav", "soil_farmer.png"), full_page=True)
    op.goto(U + "/#fieldwork"); op.click("text=Results sent"); op.wait_for_timeout(1000); op.click(f".q-item:has-text('{ref}')"); op.wait_for_timeout(500)
    op.screenshot(path=WAV.replace("officer.wav", "soil_officer.png"), full_page=True)
    b.close()
print("JS ERRORS:", errs or "none")
