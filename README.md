# SaltSense

Crop advice for salt-affected land. For a district, SaltSense ranks salt-tolerant crops on whether they grow, pay and feed,
says how sure it is, and answers by voice in Telugu, Tamil, Bengali, Gujarati, Hindi or English.
Built by Team RogueDevs (MJCET) for DATANYX'26, Problem 1802. Not a Government of India website.

Live: https://saltsense-advisory.azurewebsites.net

## What it evaluates
Soil salinity, climate, water availability, crop adaptability, market demand, economic returns, nutrition, and uncertainty.
Method and sources are on the Data and method page and in `data/sources.json`.

## Users
| Who | Sign-in | Pages |
|---|---|---|
| Farmer | none | Crop advice (voice), Ask an officer, District notices, Check reply, Report harvest |
| KVK officer | yes, one district | Farmer questions, Notices, visits and feedback, Analysis desk |
| Planner | yes | District planner (map, confidence, seed demand, validation), Analysis desk |
| Nutrition programme | yes | Nutrition and livelihood, Analysis desk |
| Admin | yes | Accounts, audit log, everything above |

Demo account passwords are in `DEMO_ACCOUNTS.local.txt` (not in git) and in the Azure app setting `DEMO_ACCOUNTS`.

## Run locally
```
python -m venv .venv
.venv\Scripts\python -m pip install -r requirements.txt pytest
copy .env.example .env   # add DATA_GOV_API_KEY and SARVAM_API_KEY; secrets are generated if missing
.venv\Scripts\python -m uvicorn app.main:app --reload
.venv\Scripts\python -m pytest -q tests
```

## Layout
- `app/engine.py` scoring engine (Maas-Hoffman, water, Monte Carlo profit and risk, labels, confidence)
- `app/analysis.py` explanations, sensitivity, crop mix, multi-year plans, planner and nutrition views
- `app/security.py` Argon2 passwords, sessions, CSRF, rate limits, encryption, audit
- `app/routes/` public, auth, staff and voice APIs
- `static/` portal (no inline scripts; strict Content Security Policy)
- `data/` crops, districts, climate and sources
- `scripts/` data fetch and build tools, `scripts/e2e_check.py` browser check

## Security
Argon2id password hashes; server-side sessions in `__Host-` HttpOnly, Secure, SameSite=Strict cookies; CSRF tokens on every
signed-in change; account lockout after 5 failed logins; per-IP rate limits; officers see only their own district;
phone numbers encrypted (Fernet) and masked, full number shown only on request and logged; audit log; strict CSP and
security headers; request size limits; parameterised SQL; API keys only on the server.
