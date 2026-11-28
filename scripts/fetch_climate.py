"""Fetch long-term climate normals for each demo district from NASA POWER (no key needed).
Writes data/climate.csv with annual and seasonal rainfall and temperatures."""
import csv, json, time
from pathlib import Path
import httpx

POINTS = {
    "krishna": (16.17, 81.13),   # Machilipatnam
    "wgodavari": (16.54, 81.52), # Bhimavaram
    "ramnad": (9.37, 78.83),     # Ramanathapuram
    "s24pgs": (22.16, 88.80),    # Gosaba, Sundarbans
    "kachchh": (23.24, 69.67),   # Bhuj
}
URL = "https://power.larc.nasa.gov/api/temporal/climatology/point"
PARAMS = "T2M,T2M_MAX,T2M_MIN,PRECTOTCORR,RH2M"
MONTHS = ["JAN","FEB","MAR","APR","MAY","JUN","JUL","AUG","SEP","OCT","NOV","DEC"]
DAYS = dict(zip(MONTHS, [31,28,31,30,31,30,31,31,30,31,30,31]))

rows = []
raw = {}
for did, (lat, lon) in POINTS.items():
    for attempt in range(4):
        try:
            r = httpx.get(URL, params={"parameters": PARAMS, "community": "AG", "latitude": lat, "longitude": lon, "format": "JSON"}, timeout=60)
            r.raise_for_status()
            break
        except Exception as e:
            print(did, "retry", attempt, type(e).__name__); time.sleep(3)
    p = r.json()["properties"]["parameter"]
    raw[did] = p
    rain = {m: p["PRECTOTCORR"][m] * DAYS[m] for m in MONTHS}
    kharif = sum(rain[m] for m in ["JUN","JUL","AUG","SEP","OCT"])
    rabi = sum(rain[m] for m in ["NOV","DEC","JAN","FEB","MAR"])
    rows.append({
        "district_id": did, "lat": lat, "lon": lon,
        "rain_annual_mm": round(sum(rain.values())), "rain_kharif_mm": round(kharif), "rain_rabi_mm": round(rabi),
        "temp_mean_c": round(p["T2M"]["ANN"], 1), "temp_max_hot_month_c": round(max(p["T2M_MAX"][m] for m in MONTHS), 1),
        "temp_min_cold_month_c": round(min(p["T2M_MIN"][m] for m in MONTHS), 1), "humidity_pct": round(p["RH2M"]["ANN"]),
        "source": "NASA POWER climatology (AG community), long-term monthly normals", "retrieved": time.strftime("%Y-%m-%d"),
    })
    print(did, rows[-1]["rain_annual_mm"], "mm", rows[-1]["temp_mean_c"], "C")

Path("data").mkdir(exist_ok=True)
with open("data/climate.csv", "w", newline="", encoding="utf-8") as f:
    w = csv.DictWriter(f, fieldnames=list(rows[0].keys())); w.writeheader(); w.writerows(rows)
Path("data/raw").mkdir(exist_ok=True)
Path("data/raw/nasa_power.json").write_text(json.dumps(raw), encoding="utf-8")
