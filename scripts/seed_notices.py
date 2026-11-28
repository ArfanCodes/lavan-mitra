"""Post factual district notices (from verified official sources) to every district on the live portal, as the admin."""
import json, sys
import httpx

U = sys.argv[1] if len(sys.argv) > 1 else "https://saltsense-advisory.azurewebsites.net"
pw = dict(l.split("\t")[:2] for l in open("DEMO_ACCOUNTS.local.txt", encoding="utf-8").read().splitlines()[4:] if "\t" in l)
districts = json.load(open("data/districts.json", encoding="utf-8"))["districts"]
COMMON = [
    ("MSP for kharif 2026-27", "Common paddy Rs 2,441 per quintal, Grade A paddy Rs 2,461, hybrid jowar Rs 4,023 and medium staple cotton Rs 8,267 (Union Cabinet decision, 13 May 2026). Sell at government procurement centres to get the support price."),
    ("MSP for rabi 2026-27", "Wheat Rs 2,585, barley Rs 2,150, and rapeseed and mustard Rs 6,200 per quintal (Union Cabinet decision, 1 October 2025)."),
    ("Get your soil tested before choosing a crop", "A soil test shows how salty your own field is. Ask your agriculture office or KVK for a Soil Health Card test, then enter the EC value in Lavan Mitra for advice that fits your field."),
]
RICE = ("Salt-tolerant rice for coastal saline land", "ICAR-CSSRI recommends CSR 23 and CSR 27 for coastal saline areas; they tolerate soil salinity up to about 10 dS/m. Ask your KVK about seed before the season, as stocks can be limited.")
COTTON = ("Cotton and mustard on saline land", "Cotton keeps full yield up to about 7.7 dS/m soil salinity and salt-tolerant mustard (CS varieties from ICAR-CSSRI) up to about 6.7 dS/m (FAO and ICAR-CSSRI). Check your soil test before sowing.")
c = httpx.Client(base_url=U, timeout=60, headers={"Origin": U})
r = c.post("/api/auth/login", json={"username": "admin", "password": pw["admin"]}); r.raise_for_status()
csrf = r.json()["csrf_token"]
existing = {(a["district_id"], a["title"]) for a in c.get("/api/officer/advisories").json() if a["active"]}
n = 0
for d in districts:
    items = COMMON + ([COTTON] if d["state_code"] == "GJ" else [RICE])
    for title, body in items:
        if (d["id"], title) in existing:
            continue
        resp = c.post("/api/officer/advisories", headers={"X-CSRF-Token": csrf}, json={"district_id": d["id"], "title": title, "body": body, "days_valid": 120})
        resp.raise_for_status(); n += 1
c.post("/api/auth/logout", headers={"X-CSRF-Token": csrf})
print("posted", n, "notices to", len(districts), "districts")
