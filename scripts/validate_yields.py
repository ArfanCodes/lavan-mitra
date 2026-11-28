"""Check the engine's rice salt penalty against real district yields.

Data: Crop Wise Area Production Yield (DES), India Data Portal, saved to data/raw/apy/apy.csv
https://ckandev.indiadataportal.com/dataset/f2bbc28c-6c7c-462b-9064-ea4c4213d466/resource/f980409d-49a2-42ae-9eb0-182365005c04
For each covered district: observed = district rice yield / yield of the rest of the state (same year),
averaged over 2013-14 to 2022-23. Predicted = rice yield kept at the district salt estimate (FAO Maas-Hoffman).
Run: python scripts/validate_yields.py"""
import collections
import csv
import sys
from pathlib import Path

import numpy as np

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
from app.engine import _rel_yield, load_data  # noqa: E402

ROOT = Path(__file__).resolve().parent.parent
NAMES = {"krishna": "Krishna", "wgodavari": "West Godavari", "egodavari": "East Godavari", "visakhapatnam": "Visakhapatnam",
         "prakasam": "Prakasam", "nellore": "Sri Potti Sriramulu Nellore", "ramnad": "Ramanathapuram", "nagapattinam": "Nagapattinam",
         "thoothukudi": "Thoothukkudi", "cuddalore": "Cuddalore", "s24pgs": "South 24 Parganas", "n24pgs": "North 24 Parganas",
         "pmedinipur": "Purba Medinipur", "bharuch": "Bharuch", "bhal": "Ahmedabad"}
YEARS = [str(y) for y in range(2013, 2023)]


def main():
    data = load_data()
    salt = data["crops"]["rice"]["salt"]
    states = {data["districts"][d]["state"] for d in NAMES}
    covered = set(NAMES.values())
    agg = collections.defaultdict(lambda: [0.0, 0.0])
    with open(ROOT / "data" / "raw" / "apy" / "apy.csv", encoding="utf-8") as f:
        for r in csv.DictReader(f):
            if r["crop_name"] == "Rice" and r["state_name"] in states and r["season"] != "Total" and r["year"][:4] in YEARS and r["area"] and r["production"]:
                a = agg[(r["state_name"], r["district_name"], r["year"][:4])]
                a[0] += float(r["area"])
                a[1] += float(r["production"])
    rng = np.random.default_rng(1)
    print(f"{'district':14} {'salt':>5} {'predicted':>9} {'observed':>8}")
    for did, name in NAMES.items():
        d = data["districts"][did]
        ratios = []
        for y in YEARS:
            a = agg.get((d["state"], name, y))
            rest = [v for k, v in agg.items() if k[0] == d["state"] and k[2] == y and k[1] not in covered]
            if a and a[0] >= 1000 and rest:
                ratios.append((a[1] / a[0]) / (sum(v[1] for v in rest) / sum(v[0] for v in rest)))
        ece = np.maximum(0, rng.normal(d["salinity"]["ece"], d["salinity"]["sd"], 5000))
        pred = float(np.mean(_rel_yield(salt["threshold"], salt["slope"], ece)))
        print(f"{did:14} {d['salinity']['ece']:5.1f} {pred:9.2f} {np.mean(ratios):8.2f}")


if __name__ == "__main__":
    main()
