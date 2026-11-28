"""Sample the ISRIC 2016 soil salinity map around each demo district (land pixels within ~10 km)."""
import json, sys
import numpy as np
import rasterio
from rasterio.windows import from_bounds

TILES = ["data/raw/isric/salMap2016-0000000000-0000098304.tif", "data/raw/isric/salMap2016-0000032768-0000098304.tif"]
POINTS = {"krishna": (16.17, 81.13), "wgodavari": (16.54, 81.52), "ramnad": (9.37, 78.83), "s24pgs": (22.16, 88.80), "kachchh": (23.24, 69.67)}
R = 0.1  # degrees, about 10 km

for t in TILES:
    with rasterio.open(t) as ds:
        print(t.split('/')[-1], ds.bounds, ds.res, ds.dtypes, "nodata", ds.nodata, ds.count)

out = {}
for did, (lat, lon) in POINTS.items():
    vals = None
    for t in TILES:
        with rasterio.open(t) as ds:
            b = ds.bounds
            if not (b.left <= lon <= b.right and b.bottom <= lat <= b.top):
                continue
            w = from_bounds(lon - R, lat - R, lon + R, lat + R, ds.transform)
            a = ds.read(1, window=w, boundless=True, fill_value=ds.nodata if ds.nodata is not None else -9999)
            a = a.astype(float).ravel()
            if ds.nodata is not None:
                a = a[a != ds.nodata]
            vals = a if vals is None else np.concatenate([vals, a])
    u, c = np.unique(vals, return_counts=True)
    out[did] = {"n": int(vals.size), "hist": {str(round(k, 3)): int(v) for k, v in zip(u[:40], c[:40])}, "mean": float(np.mean(vals)), "p50": float(np.median(vals)), "p90": float(np.percentile(vals, 90))}
    print(did, out[did]["n"], "mean", round(out[did]["mean"], 2), "p50", out[did]["p50"], "p90", out[did]["p90"], "unique", len(u))
json.dump(out, open("data/raw/isric/samples.json", "w"), indent=1)
