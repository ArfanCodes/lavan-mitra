"""Multi-turn voice assistant check. The microphone is Chrome's fake device; each recording is answered with the next
scripted transcript (speech-to-text stubbed), while understanding runs on the real Sarvam model. Speech output is
skipped. Run against a test server: python scripts/assistant_check.py <url> <speech.wav>"""
import json
import sys
from playwright.sync_api import sync_playwright

U, WAV = sys.argv[1], sys.argv[2]
SCENARIOS = {
    "soil booking by voice (Telugu)": ("te", ["నేను బందరు దగ్గర రైతును, వానాకాలంలో వరి వేస్తాను", "నా దగ్గర మట్టి వివరాలు లేవు", "అవును",
                                            "తొమ్మిది ఎనిమిది నాలుగు ఎనిమిది ఒకటి రెండు మూడు నాలుగు ఐదు ఆరు", "అవును", "అవును"]),
    "not covered place, then a covered one (Hindi)": ("hi", ["मैं हैदराबाद से हूँ", "भीमावरम", "धान", "खरीफ", "हाँ, जमीन पर सफेद परत दिखती है"]),
    "go to notices (Hindi)": ("hi", ["मुझे नोटिस देखने हैं"]),
    "ask an officer by voice (English)": ("en", ["I want to ask the agriculture officer something", "Nellore",
                                                 "When should I sow salt tolerant rice and where do I get the seed?", "my number is 9 8 7 6 5 0 1 2 3 4", "yes", "yes"]),
}
errs = []
with sync_playwright() as p:
    b = p.chromium.launch(channel="chrome", headless=True, args=["--use-fake-ui-for-media-stream", "--use-fake-device-for-media-stream",
                                                                 f"--use-file-for-fake-audio-capture={WAV}", "--autoplay-policy=no-user-gesture-required"])
    for name, (lang, lines) in SCENARIOS.items():
        ctx = b.new_context(viewport={"width": 390, "height": 844}, permissions=["microphone"])
        pg = ctx.new_page()
        pg.on("pageerror", lambda e: errs.append(str(e)))
        queue = list(lines)
        def stt(route, request, queue=queue, lang=lang):
            text = queue.pop(0) if queue else ""
            route.fulfill(status=200, content_type="application/json", body=json.dumps({"transcript": text, "language": lang, "ms": 1}))
        pg.route("**/api/voice/stt", stt)
        pg.route("**/api/voice/tts", lambda r: r.fulfill(status=503, content_type="application/json", body='{"detail":"off"}'))
        pg.goto(U + "/#home", wait_until="networkidle"); pg.evaluate("localStorage.setItem('ss_lang','en')"); pg.reload(wait_until="networkidle")
        pg.click(".orb2", force=True)
        for _ in range(120):
            pg.wait_for_timeout(500)
            if (not queue and pg.locator(".orb2.live").count() == 0 and pg.locator(".orb2.busy").count() == 0) or pg.locator(".best .crop").count():
                pg.wait_for_timeout(2500)
                break
        print("==", name)
        print("   page:", pg.evaluate("location.hash"), "| language:", pg.evaluate("document.documentElement.lang"))
        msgs = pg.locator(".msg").all_inner_texts() if pg.locator(".msg").count() else []
        for m in msgs:
            print("   >", m[:140])
        if pg.locator(".vdetails").count():
            print("   details:", " ".join(pg.inner_text(".vdetails").split()))
        if pg.locator(".best .crop").count():
            print("   ADVICE:", " ".join(pg.inner_text(".saltcard").split())[:120])
        if pg.locator(".notice-list, .notice").count() and "#notices" in pg.evaluate("location.hash"):
            print("   NOTICES page shown")
        ctx.close()
    b.close()
print("JS ERRORS:", errs or "none")
