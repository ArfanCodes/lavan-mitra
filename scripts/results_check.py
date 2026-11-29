"""Results page check: card order by profit, photos load, slider re-sorts, old boxes gone, home layout.
Run: python scripts/results_check.py <url> <out dir>"""
import os
import re
import sys
from playwright.sync_api import sync_playwright

sys.stdout.reconfigure(encoding="utf-8")
U, OUT = sys.argv[1], sys.argv[2]
errs = []


def profits(pg):
    out = []
    for c in pg.locator(".cc").all():
        txt = c.locator(".cc-money").inner_text()
        m = re.findall(r"(−?)₹([\d,]+)", txt)
        out.append((c.get_attribute("data-id"), None if not m else [(-1 if s else 1) * int(n.replace(",", "")) for s, n in m]))
    return out


with sync_playwright() as p:
    b = p.chromium.launch(channel="chrome", headless=True)
    for w, hgt in [(375, 812), (1366, 768), (1920, 1080)]:
        pg = b.new_context(viewport={"width": w, "height": hgt}).new_page()
        pg.on("pageerror", lambda e: errs.append(str(e))); pg.on("console", lambda m: m.type == "error" and errs.append(m.text))
        pg.goto(U + "/#home"); pg.evaluate("localStorage.setItem('ss_lang','en')"); pg.reload(wait_until="networkidle"); pg.wait_for_timeout(1500)
        order = pg.evaluate("Array.from(document.querySelector('.home-stack').children).map(e => e.className)")
        widths = pg.evaluate("Array.from(document.querySelector('.home-stack').children).map(e => { const r = e.getBoundingClientRect(); return [Math.round(r.left), Math.round(r.right)]; })")
        orb = pg.evaluate("(() => { const o = document.querySelector('.vbox .orb2'); const cs = getComputedStyle(o); return [cs.width, cs.height, cs.borderRadius, cs.backgroundColor, !!o.querySelector('.wb')]; })()")
        print(f"[{w}] home order {order} edges {widths} orb {orb}")
        pg.screenshot(path=os.path.join(OUT, f"home_{w}.png"))
        pg.goto(U + "/#advice"); pg.wait_for_selector(".vbox .vb-acts .btn-o.btn-s")
        pg.click(".vbox .vb-acts .btn-o.btn-s")
        pg.select_option("#f-state", "AP"); pg.select_option("#f-district", "krishna"); pg.select_option("#f-season", "kharif")
        pg.click(".lb-form .cropb[data-id=rice]"); pg.click(".salt-opts .cropb[data-id=yes]")
        pg.click(".lb-form .rowacts .btn-p"); pg.wait_for_selector(".cc", timeout=30000); pg.wait_for_timeout(1500)
        secs = pg.evaluate("Array.from(document.querySelector('.cropsec').parentElement.children).map(e => e.className.split(' ').filter(Boolean).slice(-1)[0] || e.tagName)")
        print("  sections:", secs)
        print("  old boxes:", pg.locator(".best, #f-pick, .reqcard").count(), "| soil test card:", pg.get_by_text("Get an official soil test").count())
        pr = profits(pg); print("  cards:", pr)
        p50s = [x[1][0] if x[1] else None for x in pr]
        imgs = pg.evaluate("Array.from(document.querySelectorAll('.cc img')).map(i => [i.getAttribute('src'), i.complete && i.naturalWidth > 0])")
        pg.evaluate("document.querySelectorAll('.cc img').forEach(i => i.scrollIntoView())"); pg.wait_for_timeout(1500)
        imgs = pg.evaluate("Array.from(document.querySelectorAll('.cc img, .cc-pond img')).map(i => [i.getAttribute('src').split('/').pop(), i.naturalWidth > 0])")
        print("  photos:", imgs)
        pg.locator("#salt-try").fill("14"); pg.locator("#salt-try").dispatch_event("input"); pg.wait_for_timeout(3500)
        print("  at 14 dS/m:", profits(pg), "|", pg.locator(".cropsec > .note").first.inner_text())
        print("  wider than screen:", pg.evaluate("document.documentElement.scrollWidth > window.innerWidth"))
        pg.locator(".cropsec").screenshot(path=os.path.join(OUT, f"crops_{w}.png"))
    b.close()
print("JS ERRORS:", (str(len(errs)) + " e.g. " + errs[0]) if errs else "none")
