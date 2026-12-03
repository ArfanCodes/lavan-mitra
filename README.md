# Lavan Mitra (लवण मित्र)

**Crop advice for salt-affected land, by voice, in the farmer's own language.**

For one field, Lavan Mitra checks every crop on three questions: **will it grow, will it pay, will it feed**, and says
**how sure it is**. The farmer just speaks in any of 11 Indian languages; officers, planners and nutrition programmes use
the same platform to plan soil tests, seed, schemes and food crops.

Built by **Team RogueDevs (MJCET, Hyderabad)** for **DATANYX'26, AgroTech Problem 1802**.
Independent project, not a Government of India website.

**Live:** https://lavan-mitra.azurewebsites.net

---

## The problem

India has about **6.73 million hectares** of salt-affected land, expected to reach about 16.2 million hectares by 2050.
Salt costs the country roughly **16.84 million tonnes of crop a year** (ICAR-CSSRI). Salt-tolerant crops and halophytes
exist, but farmers rarely switch, because nobody tells them, for their own field, whether a crop will grow, sell and
feed the family, or how much to trust that advice.

## What Lavan Mitra does

| For | What they get |
|---|---|
| **Farmers** (no login) | Voice assistant in 11 languages; crop cards sorted by profit with Safe, Okay or Risky; a live salt slider; one crop or a field-tested crop mix, with an optional next-season plan; Soil Health Card reading from a photo; book a soil test, ask a KVK officer, report a harvest; government schemes they may be eligible for |
| **KVK officers** (one district) | Farmer questions inbox with voice replies; field visits and soil test workflow; district notices; Analysis desk |
| **Planners** | District map with best crop and income gain; soil test priority; seed demand; stress tests (cyclone salt surge, price crash, weak monsoon); predicted vs actual harvests |
| **Nutrition programmes** | People fed per acre (protein, iron, zinc, energy); income first vs income plus food crop strategies; group livelihood options |
| **Admin** | Accounts and audit log |

Coverage today: **19 coastal districts in 4 states** (Andhra Pradesh, Tamil Nadu, West Bengal, Gujarat), **9 crops**
(regular rice, salt-tolerant CSR rice, wheat, barley, jowar, salt-tolerant CS mustard, cotton, quinoa, Salicornia) and
**11 languages** (Telugu, Tamil, Bengali, Gujarati, Hindi, English, Marathi, Kannada, Malayalam, Punjabi, Odia).

## Architecture

```
Farmer (phone)                 Officers, planners, nutrition team (laptop)
        │                                   │
        ▼                                   ▼
Website: HTML, CSS, JavaScript, Leaflet maps (strict Content Security Policy)
        │
        ▼
Server: Python, FastAPI ──────────────► Sarvam AI (voice and language only)
        │                                 saaras v4: speech to text, language detection
        ▼                                 sarvam-105b: picks district, crop, season, salt
Engine: NumPy                             sarvam-translate: 11 languages
  FAO salt formula                        bulbul v3: speaks the answer
  ML district yield model                 Document AI: reads Soil Health Cards
  1,000-season Monte Carlo
  labels, confidence, ranking
        │
        ▼
Data: JSON data files (public sources) + SQLite (questions, soil tests, notices, harvest reports, logins)

Hosted on Azure App Service, Central India
```

**The AI only listens, translates, reads and speaks. It never makes the recommendation.** Every crop, number and risk
label comes from the engine and public data. Language model output is checked against fixed lists and value ranges
before the engine uses it.

## How the engine works

For each crop on the chosen field:

1. **Salt level (ECe, dS/m).** A soil test wins. A Soil Health Card reading is converted with EC × 2.2. Without a
   test: "no salt signs" is taken as about 1 dS/m, otherwise the district estimate. Salty irrigation water raises soil
   salt to about 1.5 × the water EC (FAO Irrigation Paper 29).
2. **Harvest kept** (FAO, Maas-Hoffman): `kept % = 100 − slope × (salt − threshold)`.
3. **Normal harvest:** official state yield × the district factor from the ML model.
4. **Profit:** `harvest × price − cost`, with MSP 2026-27 or mandi prices and government A2+FL costs.
5. **1,000 simulated seasons.** Salt and rain are drawn once and shared by every crop; part of the yield swing is
   shared (a good or bad year for everyone) and part is crop-specific, sized by the ML model's measured error; prices
   are drawn per crop, with past crash chances. The same seed is used every run, so results are reproducible.
6. **Outputs:** profit range (10th to 90th percentile), typical profit, loss chance, "better than your current crop in
   X of 10 seasons", people fed per acre, and a confidence level with reasons.
7. **Label:** loses money in under 10% of seasons is **Safe**, under 30% **Okay**, otherwise **Risky**. A Safe crop
   drops to Okay if there is no sure buyer, seed is hard to find, it is out of season, it is rarely grown in the state,
   or its price has crashed before.
8. **Ranking** weights grows, pays and feeds by user: farmer 30/50/20, nutrition programme 30/30/40, planner 34/33/33.

Crop mixes are offered only when a published field trial exists for that pair (barley + mustard 6:3,
wheat + mustard 10:2, salt-tolerant rice + Salicornia in separate sections on very salty or brackish land). If none
fits, the app says so.

## ML model

District yield model, `scripts/train_yield_model.py`:

- **Data:** Ministry of Agriculture (DES) district area, production and yield, 1997-98 to 2022-23, from the India Data
  Portal. About 61,000 rows after cleaning, for rice, wheat, jowar, mustard, barley and cotton.
- **Model:** scikit-learn `HistGradientBoostingRegressor` (400 trees, learning rate 0.02, absolute error loss, strong
  regularisation). It learns a correction to each district's own 3-year average, from past district yields, the state
  trend and how the district usually compares with its state.
- **Test:** trained on seasons up to 2017-18, scored on 2018-19 to 2022-23, which it never saw.

| Method | Mean absolute error (t/ha) |
|---|---|
| State average (used before the model) | 0.446 |
| Last year's yield | 0.342 |
| District 5-year average | 0.333 |
| District 3-year average | 0.315 |
| **Lavan Mitra model** | **0.305** (median error about 10%) |

The app uses the saved predictions in `data/yield_model.json` (no ML library needed in production). The model's error
per crop sets how much the harvest swings in the simulation.

## Data

All public. Each number in the data files points to an entry in `data/sources.json` (41 sources with title, link and
year). Main sources:

| What | Source |
|---|---|
| Crop salt tolerance | FAO, The use of saline waters for crop production, Table A1.1 (Maas and Grattan); FAO Irrigation Paper 29 |
| Salt-tolerant varieties | ICAR-CSSRI (CSR rice, CS mustard), CSIR-CSMCRI (Salicornia), published quinoa studies |
| Crop water needs | FAO Irrigation Water Management Training Manual 3 |
| Yields and costs | Agricultural Statistics at a Glance 2024-25; DES district yields |
| Prices | MSP 2026-27 (kharif and rabi), Krishna district mandi rates, quinoa buyback reports |
| Nutrition | ICMR-NIN Indian Food Composition Tables 2017, RDA 2020 |
| Climate | NASA POWER long-term monthly normals |
| Salt-affected land and maps | ICAR-CSSRI, state figures, NRSC/ISRO Bhuvan salt layer, Sentinel-2 cloudless imagery (EOX) |
| Blue-Green options | ICAR-CIBA seaweed with shrimp trials, NACA |
| Schemes, NGO work, trainings | Official portals, each with a last-checked date (`data/support.json`) |

Crop photos are from Wikimedia Commons; credits are in `data/crop_photo_credits.json` and on the results page.

## Project layout

```
app/
  engine.py        scoring engine: salt, water, ML yield, Monte Carlo profit and risk, labels, confidence
  analysis.py      explanations, sensitivity, crop mix, multi-year and Blue-Green plans, planner and nutrition views
  strategy.py      one crop vs field-tested mixes, rotation, food security strategies
  support.py       scheme, NGO and training matching
  regions.py       India, state and district overview, scheme targeting
  soil.py          Soil Health Card reading
  security.py      passwords, sessions, CSRF, rate limits, encryption, audit
  routes/          public, auth, staff, voice, soil and map tile APIs
data/              crops, districts, regions, sources, schemes, crop mixes, ML predictions, translations cache
static/            website (HTML, CSS, JavaScript, images, translations)
scripts/           data and model tools, translation build, browser check scripts
tests/             pytest suite
```

## Run locally

Requires Python 3.12.

```
python -m venv .venv
.venv\Scripts\python -m pip install -r requirements.txt pytest
copy .env.example .env
```

Fill in `.env`:

| Setting | Required | How to get it |
|---|---|---|
| `SESSION_SECRET` | yes | `.venv\Scripts\python -c "import secrets; print(secrets.token_urlsafe(32))"` |
| `FIELD_ENCRYPTION_KEY` | yes | `.venv\Scripts\python -c "from cryptography.fernet import Fernet; print(Fernet.generate_key().decode())"` |
| `SARVAM_API_KEY` | for voice | Sarvam AI dashboard. Needed for voice, translation and Soil Health Card reading; crop advice, maps and staff pages work without it |
| `DATA_GOV_API_KEY` | no | data.gov.in (live mandi prices are not connected yet) |
| `APP_ENV` | no | `development` locally, `production` on Azure |

Then start the server:

```
.venv\Scripts\python -m uvicorn app.main:app --reload
```

Open http://127.0.0.1:8000. On first start the app creates the staff demo accounts (admin, district officers, planner,
nutrition) and writes their generated passwords to `DEMO_ACCOUNTS.local.txt` (git-ignored). To choose the passwords
yourself, set `DEMO_ACCOUNTS` to a JSON object of username and password before the first start; on Azure this is an
app setting. Keep `FIELD_ENCRYPTION_KEY` unchanged once data exists, or stored phone numbers can no longer be read.

**Retrain the ML model** (needs `pandas` and `scikit-learn`, and the DES file saved at `data/raw/apy/apy.csv`):
```
.venv\Scripts\python scripts\train_yield_model.py
```

**Rebuild translations** after changing UI text (uses the Sarvam key; results are cached in `data/i18n_cache.json`):
```
.venv\Scripts\python scripts\build_i18n.py
```

## Tests

```
.venv\Scripts\python -m pytest -q tests
```

53 tests cover the engine, security, voice forms, Soil Health Card reading, crop strategy, food planning and scheme
matching. Browser check scripts in `scripts/` (Playwright, with Chrome) test the live or local site at phone and desktop
sizes, for example:

```
.venv\Scripts\python scripts\results_check.py http://127.0.0.1:8000 <screenshot folder>
.venv\Scripts\python scripts\support_check.py http://127.0.0.1:8000 <screenshot folder>
```

## Deploy (Azure App Service)

The live site runs on Azure App Service (Linux, Python 3.12, Central India), app `lavan-mitra`, with the SQLite
database, audio cache and map tile cache under `/home/data`. To deploy the committed code:

```
git archive -o deploy.zip HEAD
az webapp deploy -n lavan-mitra -g saltsense-rg --src-path deploy.zip --type zip
```

Startup command: `python -m uvicorn app.main:app --host 0.0.0.0 --port 8000 --proxy-headers --forwarded-allow-ips=*`.
Keys and secrets live only in the app settings, never in the code.

## Security

Argon2id password hashes; server-side sessions in `__Host-` HttpOnly, Secure, SameSite=Strict cookies; CSRF tokens on
every signed-in change; lockout after 5 failed logins; per-IP rate limits; officers see only their own district; phone
numbers encrypted (Fernet) and masked, with every full-number view logged; audit log; strict Content Security Policy and
security headers; request size limits; parameterised SQL; API keys only on the server.

## Known limits

- Live Agmarknet mandi prices are not connected; MSP and published mandi rates are used, and the app says so.
- District salt levels are estimates for the salt-affected land in a district, so a soil test or Soil Health Card always
  overrides them.
- One officer login per district; separate logins for each officer role are not built yet.
- The Soil Health Card reader has been tested on a sample card, not yet on real farmers' cards.
- Effects of crop rotation on soil health are not measured in our sources, so the app shows them as not measured.
- State-specific schemes are not listed yet; only central schemes.

## Team

Team RogueDevs, Muffakham Jah College of Engineering and Technology (MJCET), Hyderabad:
Mohammed Arfan (lead), Zainab Ahmed, Ozier Nawaz, Saad Riyaz Mohammed.
