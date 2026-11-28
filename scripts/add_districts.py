"""Add more coastal salt-affected districts: NASA POWER climate per point, season windows, low-confidence
salinity estimates (clearly labelled), and update regions.json. Run once: python scripts/add_districts.py"""
import json
import time
from pathlib import Path

import httpx

ROOT = Path(__file__).resolve().parent.parent
MONTHS = ["JAN", "FEB", "MAR", "APR", "MAY", "JUN", "JUL", "AUG", "SEP", "OCT", "NOV", "DEC"]
DAYS = [31, 28, 31, 30, 31, 30, 31, 31, 30, 31, 30, 31]
SW = {"kharif": ["JUN", "JUL", "AUG", "SEP", "OCT"], "rabi": ["NOV", "DEC", "JAN", "FEB", "MAR"]}
NE = {"kharif": ["AUG", "SEP", "OCT", "NOV", "DEC"], "rabi": ["JAN", "FEB", "MAR", "APR"]}  # Tamil Nadu coast
NOTE = "No published district ECe survey found; regional estimate. Replace with a soil test."

NEW = [
    # id, name, local name, state, code, language, lat, lon, ece, sd, cause, water, windows
    ("egodavari", "East Godavari (Kakinada)", "తూర్పు గోదావరి (కాకినాడ)", "Andhra Pradesh", "AP", "te", 16.96, 82.25, 5.0, 2.5,
     "Brackish aquaculture and tidal creeks in the Godavari delta", "canal", SW),
    ("visakhapatnam", "Visakhapatnam", "విశాఖపట్నం", "Andhra Pradesh", "AP", "te", 17.69, 83.22, 4.0, 2.5,
     "Sea water intrusion in coastal aquifers near the city and coast", "rainfed", SW),
    ("bapatla", "Bapatla (Guntur coast)", "బాపట్ల", "Andhra Pradesh", "AP", "te", 15.90, 80.47, 5.5, 3.0,
     "Sea water intrusion and saline coastal sands", "canal", SW),
    ("prakasam", "Prakasam (Ongole)", "ప్రకాశం (ఒంగోలు)", "Andhra Pradesh", "AP", "te", 15.50, 80.05, 6.0, 3.0,
     "Low rainfall, saline groundwater and shrimp farming", "borewell", SW),
    ("nellore", "Nellore", "నెల్లూరు", "Andhra Pradesh", "AP", "te", 14.44, 79.99, 5.5, 3.0,
     "Shrimp ponds and sea water in shallow groundwater", "canal", SW),
    ("nagapattinam", "Nagapattinam", "நாகப்பட்டினம்", "Tamil Nadu", "TN", "ta", 10.77, 79.84, 5.5, 3.0,
     "Sea water flooding (2004 tsunami, cyclones) and tidal intrusion in the Cauvery delta tail", "canal", NE),
    ("thoothukudi", "Thoothukudi", "தூத்துக்குடி", "Tamil Nadu", "TN", "ta", 8.76, 78.13, 7.0, 3.5,
     "Dry climate, salt pans and saline groundwater", "rainfed", NE),
    ("cuddalore", "Cuddalore", "கடலூர்", "Tamil Nadu", "TN", "ta", 11.75, 79.75, 4.5, 2.5,
     "Sea water intrusion into coastal aquifers", "borewell", NE),
    ("n24pgs", "North 24 Parganas (Hingalganj)", "উত্তর ২৪ পরগনা (হিঙ্গলগঞ্জ)", "West Bengal", "WB", "bn", 22.45, 88.90, 5.5, 2.5,
     "Cyclone surges and tidal rivers on the Sundarbans fringe", "rainfed", SW),
    ("pmedinipur", "Purba Medinipur (Contai)", "পূর্ব মেদিনীপুর (কাঁথি)", "West Bengal", "WB", "bn", 21.78, 87.75, 5.0, 2.5,
     "Coastal saline soils and tidal flooding", "rainfed", SW),
    ("bharuch", "Bharuch", "ભરૂચ", "Gujarat", "GJ", "gu", 21.70, 72.98, 7.0, 3.5,
     "Inherently saline coastal soils and tidal ingress along the Narmada estuary", "canal", SW),
    ("bhal", "Ahmedabad (Bhal region)", "અમદાવાદ (ભાલ)", "Gujarat", "GJ", "gu", 22.25, 72.19, 9.0, 4.0,
     "Flat, poorly drained Bhal plains with saline groundwater", "rainfed", SW),
    ("jamnagar", "Jamnagar", "જામનગર", "Gujarat", "GJ", "gu", 22.47, 70.06, 7.5, 4.0,
     "Salinity ingress along the Saurashtra coast from over-drawn aquifers", "borewell", SW),
    ("bhavnagar", "Bhavnagar", "ભાવનગર", "Gujarat", "GJ", "gu", 21.76, 72.15, 7.5, 4.0,
     "Salinity ingress along the Saurashtra coast from over-drawn aquifers", "borewell", SW),
]


def climate(lat, lon, client):
    for attempt in range(4):
        try:
            r = client.get("https://power.larc.nasa.gov/api/temporal/climatology/point",
                           params={"parameters": "T2M,PRECTOTCORR,RH2M", "community": "AG", "latitude": lat, "longitude": lon, "format": "JSON"})
            r.raise_for_status()
            return r.json()["properties"]["parameter"]
        except Exception:
            time.sleep(3)
    raise RuntimeError(f"NASA POWER failed for {lat},{lon}")


def main():
    dpath = ROOT / "data" / "districts.json"
    d = json.loads(dpath.read_text(encoding="utf-8"))
    have = {x["id"] for x in d["districts"]}
    with httpx.Client(timeout=60) as client:
        for (did, name, local, state, code, lang, lat, lon, ece, sd, cause, water, win) in NEW:
            if did in have:
                continue
            p = climate(lat, lon, client)
            rain = {m: p["PRECTOTCORR"][m] * dd for m, dd in zip(MONTHS, DAYS)}
            d["districts"].append({
                "id": did, "name": name, "local_name": local, "state": state, "state_code": code, "language": lang,
                "lat": lat, "lon": lon, "cause": cause,
                "salinity": {"ece": ece, "sd": sd, "confidence": "low", "source_label": "regional estimate", "sources": [], "note": NOTE},
                "water": {"default_source": water, "note": "District default; officers can change the water source and enter water EC.", "sources": []},
                "seed_gaps": [], "buyer_adj": {},
                "climate": {"rain_annual_mm": round(sum(rain.values())), "temp_mean_c": round(p["T2M"]["ANN"], 1),
                            "humidity_pct": round(p["RH2M"]["ANN"]), "source": "NASA POWER climatology (AG community), long-term monthly normals",
                            "retrieved": time.strftime("%Y-%m-%d")},
                "seasons": {s: {"months": ms, "rain_mm": round(sum(rain[m] for m in ms))} for s, ms in win.items()},
            })
            print("added", did, round(sum(rain.values())), "mm")
    dpath.write_text(json.dumps(d, ensure_ascii=False, indent=1), encoding="utf-8")

    rpath = ROOT / "data" / "regions.json"
    r = json.loads(rpath.read_text(encoding="utf-8"))
    by_state = {}
    for x in d["districts"]:
        by_state.setdefault(x["state_code"], []).append(x["id"])
    for s in r["states"]:
        s["districts"] = by_state.get(s["code"], [])
    rpath.write_text(json.dumps(r, ensure_ascii=False, indent=1), encoding="utf-8")
    print("districts now", len(d["districts"]))


if __name__ == "__main__":
    main()
