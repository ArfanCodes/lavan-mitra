import time
from playwright.sync_api import sync_playwright
U = "https://saltsense-advisory.azurewebsites.net"
pw = dict(l.split("\t")[:2] for l in open("DEMO_ACCOUNTS.local.txt", encoding="utf-8").read().splitlines()[4:] if "\t" in l)
with sync_playwright() as p:
    b = p.chromium.launch(channel="chrome", headless=True)
    pg = b.new_context(viewport={"width": 1366, "height": 900}).new_page()
    tiles = []
    pg.on("response", lambda r: "/tiles/sat/" in r.url and tiles.append((r.status, r.headers.get("x-cache"))))
    pg.goto(U + "/#login"); pg.fill("#l-user", "planner"); pg.fill("#l-pass", pw["planner"]); pg.click("form button[type=submit]")
    t = time.time(); pg.wait_for_selector(".leaflet-tile-loaded", timeout=30000); pg.wait_for_load_state("networkidle"); print("India map tiles ready in", round(time.time() - t, 2), "s")
    pg.click("text=Andhra Pradesh >> nth=0"); t = time.time(); pg.wait_for_load_state("networkidle"); print("State map ready in", round(time.time() - t, 2), "s")
    pg.click("button.q-item >> nth=0"); t = time.time(); pg.wait_for_load_state("networkidle"); print("District map ready in", round(time.time() - t, 2), "s")
    print("tiles:", len(tiles), "server cache hits:", sum(1 for s, c in tiles if c == "hit"), "errors:", sum(1 for s, c in tiles if s != 200))
    b.close()
