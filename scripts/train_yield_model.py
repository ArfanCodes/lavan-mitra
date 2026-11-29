"""Train the district yield model and write data/yield_model.json.

Data: Crop Wise Area Production Yield (DES, Ministry of Agriculture), 1997-98 to 2022-23, every district in India,
from the India Data Portal (saved to data/raw/apy/apy.csv, not committed):
https://ckandev.indiadataportal.com/dataset/f2bbc28c-6c7c-462b-9064-ea4c4213d466/resource/f980409d-49a2-42ae-9eb0-182365005c04

What it predicts: next season's yield (tonnes per hectare) of a crop in a district and season, from that district's own
past yields and its state's past yields. Gradient boosted trees on log yield.
How it is tested: trained only on seasons up to 2017-18, then scored on 2018-19 to 2022-23 (later years it never saw),
against simple baselines (last year's yield, 3-year and 5-year averages).
How the app uses it: district factor = predicted district yield / recent state yield. The engine multiplies the official
state yield (data/crops.json) by this factor, so a high-yield delta district is not treated like an average one.
Run: python scripts/train_yield_model.py   (needs pandas and scikit-learn; the app itself does not)"""
import json
import sys
from pathlib import Path

import numpy as np
import pandas as pd
from sklearn.ensemble import HistGradientBoostingRegressor

ROOT = Path(__file__).resolve().parent.parent
CROPS = {"Rice": "rice", "Wheat": "wheat", "Jowar": "jowar", "Rapeseed &Mustard": "mustard", "Barley": "barley", "Cotton(Lint)": "cotton"}
# DES seasons to the app's two seasons. West Bengal records aman rice as Winter and boro rice as Summer.
SEASONS = {"Kharif": "kharif", "Autumn": "kharif", "Winter": "kharif", "Rabi": "rabi", "Summer": "rabi"}
TEST_FROM = 2018
OURS = {"krishna": ("Andhra Pradesh", ["Krishna"]), "wgodavari": ("Andhra Pradesh", ["West Godavari"]),
        "egodavari": ("Andhra Pradesh", ["East Godavari"]), "visakhapatnam": ("Andhra Pradesh", ["Visakhapatnam"]),
        "bapatla": ("Andhra Pradesh", ["Bapatla", "Guntur"]), "prakasam": ("Andhra Pradesh", ["Prakasam"]),
        "nellore": ("Andhra Pradesh", ["Sri Potti Sriramulu Nellore"]), "ramnad": ("Tamil Nadu", ["Ramanathapuram"]),
        "nagapattinam": ("Tamil Nadu", ["Nagapattinam"]), "thoothukudi": ("Tamil Nadu", ["Thoothukkudi"]),
        "cuddalore": ("Tamil Nadu", ["Cuddalore"]), "s24pgs": ("West Bengal", ["South 24 Parganas"]),
        "n24pgs": ("West Bengal", ["North 24 Parganas"]), "pmedinipur": ("West Bengal", ["Purba Medinipur"]),
        "kachchh": ("Gujarat", ["Kachchh"]), "bharuch": ("Gujarat", ["Bharuch"]), "bhal": ("Gujarat", ["Ahmedabad"]),
        "jamnagar": ("Gujarat", ["Jamnagar"]), "bhavnagar": ("Gujarat", ["Bhavnagar"])}
FEATS = ["lag1", "lag2", "mean3", "mean5", "std5", "trend5", "n_hist", "st_lag1", "st_mean3", "st_trend", "ratio5", "r_lag1", "log_area1", "year", "crop", "season", "state"]
CATS = ["crop", "season", "state"]


def load() -> pd.DataFrame:
    d = pd.read_csv(ROOT / "data" / "raw" / "apy" / "apy.csv", usecols=["year", "state_name", "district_name", "crop_name", "season", "area", "production"])
    d = d[d.crop_name.isin(CROPS) & d.season.isin(SEASONS)].copy()
    d = d[(d.area > 0) & (d.production > 0)]
    d["crop"] = d.crop_name.map(CROPS)
    d["season"] = d.season.map(SEASONS)
    d["year"] = d.year.str[:4].astype(int)
    g = d.groupby(["state_name", "district_name", "crop", "season", "year"], as_index=False)[["area", "production"]].sum()
    g["y"] = g.production / g.area
    g = g[(g.y > 0.02) & (g.y < 15)]  # drop obvious unit errors
    return g


def features(g: pd.DataFrame) -> pd.DataFrame:
    g = g.sort_values("year").copy()
    st = g.groupby(["state_name", "crop", "season", "year"])[["area", "production"]].sum()
    st = (st.production / st.area).rename("st_y").reset_index()
    st = st.sort_values("year")
    sk = ["state_name", "crop", "season"]
    st["st_lag1"] = st.groupby(sk).st_y.shift(1)
    st["st_mean3"] = st.groupby(sk).st_y.transform(lambda s: s.shift(1).rolling(3, min_periods=1).mean())
    g = g.merge(st, on=sk + ["year"], how="left")
    k = ["state_name", "district_name", "crop", "season"]
    grp = g.groupby(k)
    g["lag1"] = grp.y.shift(1)
    g["lag2"] = grp.y.shift(2)
    g["trend5"] = grp.y.transform(lambda s: s.shift(1).rolling(5, min_periods=3).apply(lambda v: np.polyfit(np.arange(len(v)), v, 1)[0] / max(v.mean(), 1e-3), raw=True))
    g["mean3"] = grp.y.transform(lambda s: s.shift(1).rolling(3, min_periods=1).mean())
    g["mean5"] = grp.y.transform(lambda s: s.shift(1).rolling(5, min_periods=1).mean())
    g["std5"] = grp.y.transform(lambda s: s.shift(1).rolling(5, min_periods=2).std())
    g["n_hist"] = grp.cumcount()
    g["rel"] = g.y / g.st_y
    g["ratio5"] = grp.rel.transform(lambda s: s.shift(1).rolling(5, min_periods=1).mean())
    g["r_lag1"] = grp.rel.shift(1)
    g["st_trend"] = g.st_lag1 / g.st_mean3
    g["log_area1"] = np.log1p(grp.area.shift(1))
    g["state"] = g.state_name
    return g


def model() -> HistGradientBoostingRegressor:
    # Absolute-error loss so a few bad source rows do not pull the fit; strong regularisation so corrections stay small.
    return HistGradientBoostingRegressor(loss="absolute_error", max_iter=400, learning_rate=0.02, max_leaf_nodes=15, min_samples_leaf=400,
                                         l2_regularization=10.0, categorical_features=[FEATS.index(c) for c in CATS], random_state=7)


def xmat(df: pd.DataFrame, cats: dict) -> np.ndarray:
    x = df[FEATS].copy()
    for c in CATS:
        x[c] = x[c].map(cats[c]).fillna(-1)
    return x.to_numpy(dtype=float)


def main():
    g = features(load())
    data = g[(g.n_hist >= 2) & g.lag1.notna() & g.st_lag1.notna()].copy()
    # Rows that jump more than 4 times above or below the district's own 3-year average are almost always unit or
    # typing errors in the source (for example cotton entered in bales). They are removed from training and testing alike.
    jump = data.y / data.mean3
    data = data[(jump < 4) & (jump > 0.25)]
    cats = {c: {v: i for i, v in enumerate(sorted(data[c].unique()))} for c in CATS}
    train, test = data[data.year < TEST_FROM], data[data.year >= TEST_FROM]
    m = model().fit(xmat(train, cats), np.log(train.y / train.mean3))
    pred = test.mean3 * np.exp(m.predict(xmat(test, cats)))
    test = test.assign(pred=pred, state_avg=test.st_mean3)

    def score(col, df):
        e = (df[col] - df.y).abs()
        return {"mae_t_ha": round(float(e.mean()), 3), "mape_pct": round(float((e / df.y).mean() * 100), 1),
                "median_ape_pct": round(float((e / df.y).median() * 100), 1)}

    report = {"rows_train": int(len(train)), "rows_test": int(len(test)), "test_years": f"{TEST_FROM}-{TEST_FROM - 1999:02d} to 2022-23",
              "model": score("pred", test), "baselines": {b: score(b, test) for b in ("state_avg", "lag1", "mean3", "mean5")}, "by_crop": {}}
    resid = np.log(test.y) - np.log(test.pred)
    for c in sorted(test.crop.unique()):
        t = test[test.crop == c]
        r = resid[test.crop == c]
        report["by_crop"][c] = {"n": int(len(t)), "model": score("pred", t), "mean3": score("mean3", t), "state_avg": score("state_avg", t),
                                "log_sd": round(float(r.std()), 3)}
    print(json.dumps(report, indent=1))

    # Refit on every season, then predict the next season for the districts the app covers.
    full = model().fit(xmat(data, cats), np.log(data.y / data.mean3))
    last = g.year.max()
    nxt = []
    for key, grp in g.groupby(["state_name", "district_name", "crop", "season"]):
        grp = grp.sort_values("year")
        ys = grp.y.to_numpy()
        if len(ys) < 3 or grp.year.iloc[-1] < last - 2:
            continue
        st_hist = g[(g.state_name == key[0]) & (g.crop == key[2]) & (g.season == key[3])].groupby("year")[["area", "production"]].sum()
        st_y = (st_hist.production / st_hist.area).sort_index()
        rel = (grp.set_index("year").y / st_y.reindex(grp.year).to_numpy()).to_numpy()
        nxt.append({"state_name": key[0], "district_name": key[1], "crop": key[2], "season": key[3], "year": last + 1,
                    "lag1": ys[-1], "lag2": ys[-2], "mean3": ys[-3:].mean(),
                    "trend5": (np.polyfit(np.arange(len(ys[-5:])), ys[-5:], 1)[0] / max(ys[-5:].mean(), 1e-3)) if len(ys) >= 3 else np.nan,
                    "st_trend": st_y.iloc[-1] / st_y.iloc[-3:].mean(), "r_lag1": ys[-1] / st_y.iloc[-1], "mean5": ys[-5:].mean(), "std5": ys[-5:].std(ddof=1) if len(ys) >= 2 else np.nan,
                    "n_hist": len(ys), "st_lag1": st_y.iloc[-1], "st_mean3": st_y.iloc[-3:].mean(), "ratio5": np.nanmean(rel[-5:]),
                    "log_area1": np.log1p(grp.area.iloc[-1]), "state": key[0], "st_ref": st_y.iloc[-3:].mean(), "last_year": int(grp.year.iloc[-1])})
    nxt = pd.DataFrame(nxt)
    nxt["pred"] = nxt.mean3 * np.exp(full.predict(xmat(nxt, cats)))

    out = {}
    for did, (state, names) in OURS.items():
        for name in names:
            rows = nxt[(nxt.state_name == state) & (nxt.district_name == name)]
            if rows.empty:
                continue
            for _, r in rows.iterrows():
                out.setdefault(did, {}).setdefault(r.crop, {})[r.season] = {
                    "pred_t_ha": round(float(r.pred), 2), "state_t_ha": round(float(r.st_ref), 2),
                    "factor": round(float(r.pred / r.st_ref), 3), "last_t_ha": round(float(r.lag1), 2),
                    "mean5_t_ha": round(float(r.mean5), 2), "years": int(r.n_hist), "from": name}
            break
    result = {"_about": "District yield model: gradient boosted trees on DES district crop yields 1997-98 to 2022-23. "
                        "Learns a correction to the district's 3-year average; factor = prediction / recent state yield.",
              "source": "apy_des", "predicts_year": f"{last + 1}-{(last + 2) % 100:02d}", "test": report, "districts": out}
    (ROOT / "data" / "yield_model.json").write_text(json.dumps(result, indent=1), encoding="utf-8")
    print("districts with predictions:", len(out), "of", len(OURS), file=sys.stderr)
    for did in OURS:
        r = out.get(did, {}).get("rice", {})
        print(did, {s: (v["pred_t_ha"], v["factor"]) for s, v in r.items()}, file=sys.stderr)


if __name__ == "__main__":
    main()
