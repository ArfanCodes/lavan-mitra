"""Check the salt question: each answer, the form errors, and the results page, at phone and desktop width."""
import sys
from playwright.sync_api import sync_playwright

U = sys.argv[1] if len(sys.argv) > 1 else "http://127.0.0.1:8000"
errs = []


def flat(x, n=400):
    return " ".join(x.split())[:n]


def run(pg, answer, soil=None):
    pg.goto(U + "/#advice"); pg.reload(wait_until="networkidle"); pg.click("button.lang[lang=en]")
    pg.select_option("#f-state", "AP"); pg.select_option("#f-district", "krishna"); pg.select_option("#f-season", "kharif")
    pg.click(".cropb[data-id=rice]")
    pg.click(".lb-form .rowacts .btn-p"); print("  error with no salt answer:", pg.inner_text(".lb-form .err"))
    pg.click(f".salt-opts .cropb[data-id={answer}]")
    if answer == "card":
        print("  soil box shown:", pg.is_visible("#f-soil"))
        pg.click(".lb-form .rowacts .btn-p"); print("  error with empty card value:", pg.inner_text(".lb-form .err"))
        pg.fill("#f-soil", soil)
    pg.click(".lb-form .rowacts .btn-p"); pg.wait_for_selector(".kv")
    print("  confirm:", flat(pg.inner_text(".kv")))
    pg.click(".rowacts .btn-p >> nth=0"); pg.wait_for_selector(".best .crop", timeout=20000)
    print("  salt card:", flat(pg.inner_text(".saltcard"), 300))
    print("  best heading:", pg.inner_text(".best .top"), "|", pg.inner_text(".best .crop"))
    print("  page wider than screen:", pg.evaluate("document.documentElement.scrollWidth > window.innerWidth"))


with sync_playwright() as p:
    b = p.chromium.launch(channel="chrome", headless=True)
    for w, h in [(390, 844), (1280, 900)]:
        pg = b.new_context(viewport={"width": w, "height": h}).new_page()
        pg.on("pageerror", lambda e: errs.append(str(e))); pg.on("console", lambda m: m.type == "error" and errs.append(m.text))
        for ans, soil in [("yes", None), ("no", None), ("unsure", None), ("card", "1.0")] if w == 390 else [("no", None)]:
            print(f"[{w}px] answer={ans}"); run(pg, ans, soil)
        if w == 390:
            pg.screenshot(path=sys.argv[2] if len(sys.argv) > 2 else "salt_no.png", full_page=True)
    b.close()
print("JS ERRORS:", errs or "none")
