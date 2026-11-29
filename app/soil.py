"""Soil Health Card reading and soil test values.

A photo or PDF of a card is read by Sarvam Vision (Document AI parse). The card text, or an officer's spoken
results, is then turned into numbers by Sarvam's language model. Every value is checked against a plausible range;
anything outside it is dropped. Nothing here invents a value that is not on the card or in the officer's words."""
from __future__ import annotations

import json
import re
import time

import httpx
from fastapi import HTTPException

from app import config

SARVAM = "https://api.sarvam.ai"
_client = httpx.Client(timeout=httpx.Timeout(30.0, connect=5.0))
LANG_CODES = {"te": "te-IN", "ta": "ta-IN", "bn": "bn-IN", "gu": "gu-IN", "hi": "hi-IN", "en": "en-IN",
              "mr": "mr-IN", "kn": "kn-IN", "ml": "ml-IN", "pa": "pa-IN", "od": "od-IN"}

# name: (unit, low, high)
FIELDS = {
    "ec": ("dS/m", 0, 40), "ph": ("", 3, 11), "oc": ("%", 0, 10), "n": ("kg/ha", 0, 2000), "p": ("kg/ha", 0, 600),
    "k": ("kg/ha", 0, 3000), "s": ("ppm", 0, 500), "zn": ("ppm", 0, 50), "b": ("ppm", 0, 20), "fe": ("ppm", 0, 500),
    "esp": ("%", 0, 100), "sar": ("", 0, 100), "water_ec": ("dS/m", 0, 60), "water_sar": ("", 0, 100),
}
PROMPT = """You read a soil test (a Soil Health Card or an officer's spoken results) and return one JSON object only.
Keys (use null when the value is not given; numbers only, no units):
"ec": soil electrical conductivity in dS/m (mS/cm is the same number; if given in uS/cm or micromhos/cm divide by 1000),
"ec_method": "1:2" if measured in 1:2 soil water extract or 1:2.5, "paste" if saturated paste extract (ECe), else null,
"ph": soil pH, "oc": organic carbon in %, "n": available nitrogen kg/ha, "p": available phosphorus kg/ha,
"k": available potassium kg/ha, "s": sulphur ppm, "zn": zinc ppm, "b": boron ppm, "fe": iron ppm,
"esp": exchangeable sodium percentage, "sar": sodium adsorption ratio of soil,
"water_ec": irrigation water EC in dS/m, "water_sar": irrigation water SAR,
"village": village name in English letters or null, "sample_date": date of sampling as written or null.
Copy only numbers that are actually present. Never guess or calculate a missing value."""


def _headers() -> dict:
    if not config.SARVAM_API_KEY:
        raise HTTPException(status_code=503, detail="Card reading is not set up.")
    return {"api-subscription-key": config.SARVAM_API_KEY}


def card_text(data: bytes, filename: str, ctype: str, language: str) -> str:
    """OCR a card photo or PDF with Sarvam Vision. Returns plain text (tables kept as rows)."""
    try:
        r = _client.post(f"{SARVAM}/doc-ai/v1/job/parse", headers=_headers(),
                         files={"file": (filename, data, ctype)},
                         data={"language": LANG_CODES.get(language, "en-IN"), "output_format": "md"})
        if r.status_code not in (200, 201):
            raise HTTPException(status_code=503, detail="The card reader is busy. Type the EC value instead.")
        job = r.json()["job_id"]
        started = time.time()
        status = "pending"
        while time.time() - started < 45:
            s = _client.get(f"{SARVAM}/doc-ai/v1/job/{job}/status", headers=_headers()).json()
            status = s.get("status")
            if status in ("completed", "partially_completed", "failed", "rejected"):
                break
            time.sleep(0.8)
        if status not in ("completed", "partially_completed"):
            raise HTTPException(status_code=422, detail="We could not read this card. Take a clear, flat photo in good light.")
        res = _client.get(f"{SARVAM}/doc-ai/v1/job/{job}/results", headers=_headers()).json()
    except httpx.HTTPError:
        raise HTTPException(status_code=503, detail="The card reader is busy. Type the EC value instead.")
    parts = []
    for doc in res.get("documents", []):
        for page in doc.get("pages", []):
            for b in sorted(page.get("blocks", []), key=lambda x: x.get("reading_order", 0)):
                parts.append(b.get("text") or "")
    text = "\n".join(parts)
    text = re.sub(r"</t[dh]>\s*", " | ", text)
    text = re.sub(r"</tr>", "\n", text)
    text = re.sub(r"<[^>]+>", "", text)
    text = re.sub(r"[ \t]+", " ", text)
    return re.sub(r"\n\s*\n+", "\n", text).strip()[:6000]


def values_from_text(text: str) -> dict:
    """Pick soil test numbers out of card text or spoken words."""
    try:
        r = _client.post(f"{SARVAM}/v1/chat/completions", headers=_headers(),
                         json={"model": "sarvam-105b", "temperature": 0, "max_tokens": 700, "reasoning_effort": None,
                               "messages": [{"role": "system", "content": PROMPT}, {"role": "user", "content": text[:6000]}]})
    except httpx.HTTPError:
        raise HTTPException(status_code=503, detail="The reader is busy. Type the values instead.")
    if r.status_code != 200:
        raise HTTPException(status_code=503, detail="The reader is busy. Type the values instead.")
    content = (r.json().get("choices") or [{}])[0].get("message", {}).get("content") or ""
    a, b = content.find("{"), content.rfind("}")
    try:
        raw = json.loads(content[a:b + 1]) if a >= 0 and b > a else {}
    except ValueError:
        raw = {}
    return clean_values(raw)


def clean_values(raw: dict) -> dict:
    out = {}
    for k, (_, lo, hi) in FIELDS.items():
        v = raw.get(k)
        try:
            v = float(v) if v not in (None, "") else None
        except (TypeError, ValueError):
            v = None
        if v is not None and lo <= v <= hi:
            out[k] = round(v, 2)
    if raw.get("ec_method") in ("1:2", "paste"):
        out["ec_method"] = raw["ec_method"]
    for k in ("village", "sample_date"):
        if isinstance(raw.get(k), str) and raw[k].strip():
            out[k] = raw[k].strip()[:60]
    return out


def ece_from(values: dict) -> float | None:
    """Saturated paste ECe for the crop engine. Soil Health Cards use a 1:2 extract unless they say otherwise."""
    if "ec" not in values:
        return None
    return values["ec"] if values.get("ec_method") == "paste" else round(values["ec"] * 2.2, 2)
