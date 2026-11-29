"""Regions map check: India layers, state and district drill-down, basemap switch, console errors.
Run: python scripts/regions_check.py <url> <user> <password> <out dir>"""
import os
import sys
from playwright.sync_api import sync_playwright

U, USER, PW, OUT = sys.argv[1:5]
errs = []
with sync_playwright() as p:
    b = p.chromium.launch(channel="chrome", headless=True)
    for w, hgt in [(1366, 900), (390, 844)]:
        pg = b.new_context(viewport={"width": w, "height": hgt}).new_page()
        pg.on("pageerror", lambda e: errs.append(str(e))); pg.on("console", lambda m: m.type == "error" and errs.append(m.text))
        pg.goto(U + "/#login", wait_until="networkidle"); pg.fill("#l-user", USER); pg.fill("#l-pass", PW); pg.click("form button[type=submit]"); pg.wait_for_timeout(1500)
        pg.goto(U + "/#regions"); pg.wait_for_selector(".leaflet-container", timeout=20000); pg.wait_for_timeout(6000)
        print(f"[{w}] india labels:", pg.locator(".map-lbl").count(), "| salt tiles loaded:", pg.evaluate("[...document.querySelectorAll('img.leaflet-tile')].filter(i=>i.src.includes('/tiles/salt/')&&i.complete&&i.naturalWidth).length"),
              "| wider:", pg.evaluate("document.documentElement.scrollWidth > window.innerWidth"))
        pg.screenshot(path=os.path.join(OUT, f"regions_{w}.png"))
        for k in ("saline", "sodic", "underused", "tests", "crops", "priority"):
            pg.select_option("#rg-layer", k); pg.wait_for_timeout(300)
            print(f"   layer {k}: labels", pg.locator(".map-lbl").count(), "| legend:", pg.inner_text(".map-legend b"))
        pg.select_option("#rg-layer", "salt")
        print("   priority top:", " ".join(pg.locator(".panel tbody").nth(1).locator("tr").first.inner_text().split())[:120])
        pg.locator(".panel tbody tr", has_text="Gujarat").first.click(); pg.wait_for_selector(".satmap", timeout=20000); pg.wait_for_timeout(2500)
        print("   state view labels:", pg.locator(".map-lbl").count(), "| crumbs:", pg.inner_text(".drill"))
        pg.locator(".map-lbl").first.click(); pg.wait_for_timeout(3500)
        print("   district view:", pg.inner_text(".drill"), "|", " ".join(pg.locator(".panel", has_text="Results sent to farmers").inner_text().split())[:140])
        pg.locator(".leaflet-control-layers-base label").nth(1).click(); pg.wait_for_timeout(800)
        print("   after switching to map: salt overlay still on:", pg.locator(".leaflet-control-layers-overlays input").first.is_checked())
        if w == 1366: pg.screenshot(path=os.path.join(OUT, "regions_district.png"), full_page=True)
    b.close()
print("JS ERRORS:", errs or "none")
