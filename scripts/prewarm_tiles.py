"""Pre-load the satellite tiles every demo view needs into the server cache."""
import json, math, sys, time
from concurrent.futures import ThreadPoolExecutor
import httpx

U = sys.argv[1] if len(sys.argv) > 1 else "https://saltsense-advisory.azurewebsites.net"
def tile(lat, lon, z):
    n = 1 << z; r = math.radians(lat)
    return int((lon + 180) / 360 * n), int((1 - math.asinh(math.tan(r)) / math.pi) / 2 * n)
def around(lat, lon, z, rad):
    x, y = tile(lat, lon, z)
    return {(z, x + dx, y + dy) for dx in range(-rad, rad + 1) for dy in range(-rad, rad + 1)}
want = set()
for z, rad in [(4, 2), (5, 3)]:
    want |= around(22, 80, z, rad)
regions = json.load(open("data/regions.json", encoding="utf-8"))
for s in regions["states"]:
    want |= around(s["lat"], s["lon"], 6, 3)
dists = json.load(open("data/districts.json", encoding="utf-8"))["districts"]
for d in dists:
    for z, rad in [(9, 2), (10, 3), (11, 3), (12, 4), (13, 3)]:
        want |= around(d["lat"], d["lon"], z, rad)
print(len(want), "tiles")
stats = {"hit": 0, "miss": 0, "fail": 0}
def get(t):
    z, x, y = t
    for _ in range(3):
        try:
            r = c.get(f"{U}/tiles/sat/{z}/{x}/{y}.jpg")
            if r.status_code == 200: stats[r.headers.get("x-cache", "miss")] += 1; return
            if r.status_code == 404: return
        except httpx.HTTPError:
            time.sleep(1)
    stats["fail"] += 1
c = httpx.Client(timeout=30)
t0 = time.time()
def paced(t):
    get(t); time.sleep(0.5)
with ThreadPoolExecutor(4) as ex: list(ex.map(paced, sorted(want)))
print(stats, f"{time.time()-t0:.0f}s")
