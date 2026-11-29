"""Drive the voice conversation with a recorded voice (Chrome fake microphone) and print what the page did.
Run: python scripts/voice_check.py <site url> <speech.wav> [seconds]"""
import sys
from playwright.sync_api import sync_playwright

U, WAV = sys.argv[1], sys.argv[2]
SECS = int(sys.argv[3]) if len(sys.argv) > 3 else 40
errs = []
with sync_playwright() as p:
    b = p.chromium.launch(channel="chrome", headless=True, args=["--use-fake-ui-for-media-stream", "--use-fake-device-for-media-stream",
                                                                 f"--use-file-for-fake-audio-capture={WAV}", "--autoplay-policy=no-user-gesture-required"])
    pg = b.new_context(viewport={"width": 390, "height": 844}, permissions=["microphone"]).new_page()
    pg.on("pageerror", lambda e: errs.append(str(e))); pg.on("console", lambda m: m.type == "error" and errs.append(m.text))
    pg.goto(U + "/#advice", wait_until="networkidle")
    pg.evaluate("localStorage.setItem('ss_lang','en')"); pg.reload(wait_until="networkidle")
    print("start:", " | ".join(pg.locator(".msg").all_inner_texts()))
    pg.click(".orb2", force=True)
    for i in range(SECS):
        pg.wait_for_timeout(1000)
        if pg.locator(".best .crop").count():
            break
    print("lang now:", pg.evaluate("document.documentElement.lang"))
    if pg.locator(".best .crop").count():
        print("RESULTS:", " ".join(pg.inner_text("#view").split())[:900])
        pg.locator("#salt-try").fill("2")
        pg.dispatch_event("#salt-try", "input")
        print("slider at 2:", " ".join(pg.inner_text(".saltbars").split())[:300])
        pg.locator(".sb-btn").first.click(); pg.wait_for_timeout(1500)
        print("tapped row ->", pg.input_value("#f-pick"))
        print("wider than screen:", pg.evaluate("document.documentElement.scrollWidth > window.innerWidth"))
    else:
        print("chat:", " || ".join(pg.locator(".msg").all_inner_texts()))
        print("details:", " ".join(pg.inner_text(".vdetails").split()))
        print("status:", pg.inner_text(".vstatus"))
    pg.screenshot(path=WAV.replace(".wav", ".png"), full_page=True)
    b.close()
print("JS ERRORS:", errs or "none")
