"""Voice filling of Ask an Officer and Report Harvest (speech-to-text stubbed, real understanding), notice Listen/Stop,
and the one-page advice PDF. Run against a test server only:
python scripts/forms_check.py <url> <speech.wav> <out dir> <officer user> <officer password>"""
import io
import json
import os
import sys

import httpx
from playwright.sync_api import sync_playwright
from pypdf import PdfReader

U, WAV, OUT, USER, PW = sys.argv[1:6]
errs = []


def scripted(pg, lines, lang):
    q = list(lines)
    pg.route("**/api/voice/stt", lambda r, req: r.fulfill(status=200, content_type="application/json",
                                                          body=json.dumps({"transcript": q.pop(0) if q else "", "language": lang, "ms": 1})))
    pg.route("**/api/voice/tts", lambda r, req: r.fulfill(status=503, content_type="application/json", body='{"detail":"off"}'))
    return q


def run_until(pg, done, secs=60):
    for _ in range(secs * 2):
        pg.wait_for_timeout(500)
        if done():
            return True
    return False


# a notice to listen to
c = httpx.Client(base_url=U)
csrf = c.post("/api/auth/login", json={"username": USER, "password": PW}).json()["csrf_token"]
c.post("/api/officer/advisories", headers={"X-CSRF-Token": csrf},
       json={"district_id": "krishna", "title": "Seed camp at KVK", "body": "Salt tolerant rice seed CSR 27 is available at the KVK this week.", "days_valid": 10})

with sync_playwright() as p:
    b = p.chromium.launch(channel="chrome", headless=True, args=["--use-fake-ui-for-media-stream", "--use-fake-device-for-media-stream",
                                                                 f"--use-file-for-fake-audio-capture={WAV}", "--autoplay-policy=no-user-gesture-required"])
    def page(lang="en"):
        ctx = b.new_context(viewport={"width": 390, "height": 844}, permissions=["microphone"], accept_downloads=True)
        pg = ctx.new_page()
        pg.on("pageerror", lambda e: errs.append(str(e))); pg.on("console", lambda m: m.type == "error" and errs.append(m.text))
        pg.goto(U + "/#home", wait_until="networkidle"); pg.evaluate(f"localStorage.setItem('ss_lang','{lang}')")
        return ctx, pg

    # Ask an Officer by voice
    ctx, pg = page()
    q = scripted(pg, ["I am from Nellore. My rice leaves are turning yellow near the bunds, what should I do?", "9 8 4 8 0 1 2 3 4 5", "yes", "yes"], "en")
    pg.goto(U + "/#ask", wait_until="networkidle"); pg.reload(wait_until="networkidle")
    pg.click(".vf-bar .orb2", force=True)
    run_until(pg, lambda: pg.locator(".ref").count() > 0 or (not q and pg.locator(".vf-bar .orb2.live, .vf-bar .orb2.busy").count() == 0))
    print("ASK sent:", pg.locator(".ref").inner_text() if pg.locator(".ref").count() else "NO", "| page:", " ".join(pg.inner_text("#view").split())[:160])
    ctx.close()

    # Report Harvest by voice
    ctx, pg = page()
    q = scripted(pg, ["I am from Kakinada. This kharif 2026 I grew paddy and got 18 quintals per acre. There was flooding and low price.", "yes"], "en")
    pg.goto(U + "/#report", wait_until="networkidle"); pg.reload(wait_until="networkidle")
    pg.click(".vf-bar .orb2", force=True)
    seen = {}
    def watch():
        if pg.locator("#r-yield").count():
            seen.update({k: pg.input_value("#r-" + k) for k in ("district", "crop", "season", "year", "yield")})
            seen["problems"] = [x for x in ("flooding", "low_price", "salt") if pg.is_checked("#p-" + x)]
        return pg.locator(".ok-box").count() > 0
    run_until(pg, watch)
    print("REPORT filled:", seen, "| sent:", pg.locator(".ok-box").inner_text() if pg.locator(".ok-box").count() else "NO")
    ctx.close()

    # Notice Listen -> Stop
    ctx, pg = page()
    pg.goto(U + "/#notices", wait_until="networkidle"); pg.reload(wait_until="networkidle")
    pg.select_option("#n-district", "krishna"); pg.wait_for_timeout(1200)
    btn = pg.locator("#view .card .btn-n").first
    btn.click(); pg.wait_for_timeout(300)
    print("NOTICE after Listen:", btn.inner_text(), "| playing class:", "playing" in (btn.get_attribute("class") or ""))
    btn.click(); pg.wait_for_timeout(300)
    print("NOTICE after Stop:", btn.inner_text(), "| playing class:", "playing" in (btn.get_attribute("class") or ""))
    ctx.close()

    # Advice PDF in Telugu and English
    for lang in ("te", "en"):
        ctx, pg = page(lang)
        pg.goto(U + "/#advice", wait_until="networkidle"); pg.reload(wait_until="networkidle")
        pg.click(".vbox .lb-form .rowacts .btn-o.btn-s")
        pg.select_option("#f-state", "AP"); pg.select_option("#f-district", "krishna"); pg.select_option("#f-season", "kharif")
        pg.click(".cropb[data-id=rice]"); pg.click(".salt-opts .cropb[data-id=yes]"); pg.click(".lb-form .rowacts .btn-p")
        pg.wait_for_selector(".best .crop", timeout=20000); pg.wait_for_timeout(2500)
        with pg.expect_download() as dl:
            pg.locator(".best .rowacts button").nth(1).click()
        path = os.path.join(OUT, f"advice_{lang}.pdf"); dl.value.save_as(path)
        r = PdfReader(path)
        page0 = r.pages[0]
        img = list(page0.images)[0]
        open(os.path.join(OUT, f"advice_{lang}.jpg"), "wb").write(img.data)
        print(f"PDF {lang}: name={dl.value.suggested_filename} pages={len(r.pages)} size={os.path.getsize(path)//1024}KB box={page0.mediabox.width}x{page0.mediabox.height}")
        ctx.close()
    b.close()
print("JS ERRORS:", errs or "none")
