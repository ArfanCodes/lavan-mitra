"""Orb tap behaviour: tap to stop, silence, tap while speaking, rapid taps. Run: python scripts/tap_check.py <url> <silent.wav> <speech.wav>"""
import json
import sys
from playwright.sync_api import sync_playwright

U, SILENT, SPEECH = sys.argv[1:4]
errs = []


def state(pg):
    cls = pg.get_attribute(".orb2", "class") or ""
    mode = "live" if "live" in cls else "busy" if "busy" in cls else "speaking" if "speaking" in cls else "idle"
    msgs = pg.locator(".msg").all_inner_texts()
    return mode, sum("could not hear" in m for m in msgs), len(msgs)


def page(b, wav_ctx, stub_stt=None):
    ctx = b.new_context(viewport={"width": 390, "height": 844}, permissions=["microphone"])
    pg = ctx.new_page()
    pg.on("pageerror", lambda e: errs.append(str(e)))
    recs = {"n": 0}
    def stt(route, request):
        recs["n"] += 1
        route.fulfill(status=200, content_type="application/json", body=json.dumps({"transcript": stub_stt or "", "language": "en", "ms": 1}))
    pg.route("**/api/voice/stt", stt)
    pg.goto(U + "/#home", wait_until="networkidle"); pg.evaluate("localStorage.setItem('ss_lang','en')"); pg.reload(wait_until="networkidle")
    return ctx, pg, recs


with sync_playwright() as p:
    def browser(wav):
        return p.chromium.launch(channel="chrome", headless=True, args=["--use-fake-ui-for-media-stream", "--use-fake-device-for-media-stream",
                                                                         f"--use-file-for-fake-audio-capture={wav}", "--autoplay-policy=no-user-gesture-required"])
    b = browser(SILENT)
    ctx, pg, recs = page(b, SILENT)
    pg.click(".orb2", force=True); pg.wait_for_timeout(700); print("1. tap to talk ->", state(pg)[0])
    pg.click(".orb2", force=True); pg.wait_for_timeout(2500); print("   tap to stop at once ->", state(pg), "(want idle, 0 'could not hear')")
    pg.click(".orb2", force=True); pg.wait_for_timeout(32000)
    print("2. say nothing for 30 s ->", state(pg), "(want idle, at most 1 'could not hear' shown)")
    for _ in range(6):
        pg.click(".orb2", force=True); pg.wait_for_timeout(150)
    pg.wait_for_timeout(3000)
    m = state(pg); print("3. six rapid taps ->", m, "| recordings open:", pg.evaluate("navigator.mediaDevices ? 'ok' : ''"))
    ctx.close(); b.close()
    b = browser(SPEECH)
    ctx, pg, recs = page(b, SPEECH, stub_stt="Bhimavaram")
    pg.click(".orb2", force=True)
    for _ in range(60):
        pg.wait_for_timeout(250)
        if state(pg)[0] == "speaking":
            break
    print("4. assistant speaking ->", state(pg)[0])
    pg.click(".orb2", force=True); pg.wait_for_timeout(4000)
    print("   tap while speaking ->", state(pg), "(want idle, not listening)")
    ctx.close(); b.close()
print("JS ERRORS:", errs or "none")
