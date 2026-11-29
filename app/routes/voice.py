"""Voice and translation through Sarvam AI. The key stays on the server.
Speech is cached on disk by a hash of (language, text) so repeated phrases play instantly.
The AI only listens, translates and speaks; it never produces advice or numbers."""
from __future__ import annotations

import hashlib
import re
import json
import threading
import time

import httpx
from fastapi import APIRouter, Depends, File, Form, HTTPException, UploadFile
from fastapi.responses import Response

from app import config, security
from app.schemas import FormFillRequest, TranslateRequest, TTSRequest, UnderstandRequest

router = APIRouter(prefix="/api/voice")
SARVAM = "https://api.sarvam.ai"
LANG_CODES = {"te": "te-IN", "ta": "ta-IN", "bn": "bn-IN", "gu": "gu-IN", "hi": "hi-IN", "en": "en-IN",
              "mr": "mr-IN", "kn": "kn-IN", "ml": "ml-IN", "pa": "pa-IN", "od": "od-IN"}
CODE_TO_LANG = {v: k for k, v in LANG_CODES.items()}
ALLOWED_AUDIO = {"audio/webm", "audio/ogg", "audio/wav", "audio/x-wav", "audio/mpeg", "audio/mp4", "audio/aac", "video/webm"}
MAX_AUDIO = 2_500_000
_client = httpx.Client(timeout=httpx.Timeout(20.0, connect=5.0), limits=httpx.Limits(max_keepalive_connections=5))
_lock = threading.Lock()


def _headers() -> dict:
    if not config.SARVAM_API_KEY:
        raise HTTPException(status_code=503, detail="Voice service is not set up.")
    return {"api-subscription-key": config.SARVAM_API_KEY}


def _cache_path(kind: str, key: str):
    d = config.AUDIO_CACHE_DIR / kind
    d.mkdir(parents=True, exist_ok=True)
    return d / key


@router.post("/stt", dependencies=[Depends(security.rate_limit("stt", 20, 60)), Depends(security.same_origin)])
async def speech_to_text(audio: UploadFile = File(...), language: str = Form("unknown")):
    ctype = (audio.content_type or "").split(";")[0].strip().lower()
    if ctype not in ALLOWED_AUDIO:
        raise HTTPException(status_code=415, detail="Send audio as WebM, OGG, WAV, MP3 or M4A.")
    data = await audio.read(MAX_AUDIO + 1)
    if len(data) > MAX_AUDIO:
        raise HTTPException(status_code=413, detail="Recording is too long. Keep it under 30 seconds.")
    if len(data) < 500:
        raise HTTPException(status_code=400, detail="We could not hear anything. Try again.")
    lang_code = LANG_CODES.get(language, "unknown")
    started = time.time()
    try:
        r = _client.post(f"{SARVAM}/speech-to-text", headers=_headers(),
                         files={"file": ("speech." + ctype.split("/")[-1], data, ctype)},
                         data={"model": "saaras:v4", "language_code": lang_code, "mode": "transcribe"})
    except httpx.HTTPError:
        raise HTTPException(status_code=503, detail="Voice service is busy. Type your answer instead.")
    if r.status_code != 200:
        raise HTTPException(status_code=503, detail="Voice service could not understand the audio. Type your answer instead.")
    j = r.json()
    return {"transcript": (j.get("transcript") or "")[:1000], "language": CODE_TO_LANG.get(j.get("language_code") or "", None),
            "ms": int((time.time() - started) * 1000)}


@router.post("/tts", dependencies=[Depends(security.rate_limit("tts", 40, 60)), Depends(security.same_origin)])
def text_to_speech(req: TTSRequest):
    key = hashlib.sha256(f"v1|{req.language}|{req.text}".encode()).hexdigest() + ".mp3"
    path = _cache_path("tts", key)
    if path.exists():
        return Response(path.read_bytes(), media_type="audio/mpeg", headers={"X-Cache": "hit", "Cache-Control": "private, max-age=86400"})
    try:
        r = _client.post(f"{SARVAM}/text-to-speech", headers=_headers(),
                         json={"text": req.text, "language_code": LANG_CODES[req.language], "model": "bulbul:v3",
                               "pace": 0.95, "output_audio_codec": "mp3", "speech_sample_rate": 24000})
    except httpx.HTTPError:
        raise HTTPException(status_code=503, detail="Voice service is busy. Read the text on screen.")
    if r.status_code != 200:
        raise HTTPException(status_code=503, detail="Voice service is busy. Read the text on screen.")
    import base64
    audio = base64.b64decode(r.json()["audios"][0])
    with _lock:
        path.write_bytes(audio)
    return Response(audio, media_type="audio/mpeg", headers={"X-Cache": "miss", "Cache-Control": "private, max-age=86400"})


@router.post("/translate", dependencies=[Depends(security.rate_limit("translate", 30, 60)), Depends(security.same_origin)])
def translate(req: TranslateRequest):
    if req.language == "en":
        return {"texts": req.texts}
    out = []
    for text in req.texts:
        key = hashlib.sha256(f"v1|{req.language}|{text}".encode()).hexdigest() + ".json"
        path = _cache_path("tr", key)
        if path.exists():
            out.append(json.loads(path.read_text(encoding="utf-8"))["t"])
            continue
        try:
            r = _client.post(f"{SARVAM}/translate", headers=_headers(),
                             json={"input": text, "source_language_code": "en-IN", "target_language_code": LANG_CODES[req.language],
                                   "model": "sarvam-translate:v1", "mode": "formal", "numerals_format": "international"})
        except httpx.HTTPError:
            out.append(text)
            continue
        if r.status_code != 200:
            out.append(text)
            continue
        t = r.json().get("translated_text") or text
        with _lock:
            path.write_text(json.dumps({"t": t}, ensure_ascii=False), encoding="utf-8")
        out.append(t)
    return {"texts": out}


# ------------------------------------------------------------------ understanding what the farmer said
# Sarvam's language model only reads the farmer's words and picks values from fixed lists below. Every value it returns
# is checked against those lists; anything else is dropped. It never gives advice or numbers of its own.
DISTRICT_HINTS = {
    "krishna": "Krishna district, Andhra Pradesh (Machilipatnam, Bandar, Avanigadda, Gudivada, Pedana, Kaikaluru)",
    "wgodavari": "West Godavari, Andhra Pradesh (Bhimavaram, Narsapur, Palakollu, Tadepalligudem)",
    "egodavari": "East Godavari, Andhra Pradesh (Kakinada, Rajahmundry, Amalapuram, Konaseema, Tuni)",
    "visakhapatnam": "Visakhapatnam, Andhra Pradesh (Vizag, Anakapalli, Bheemunipatnam)",
    "bapatla": "Bapatla, Andhra Pradesh (Guntur coast, Repalle, Chirala, Nizampatnam)",
    "prakasam": "Prakasam, Andhra Pradesh (Ongole, Kandukur, Chimakurthi)",
    "nellore": "Nellore, Andhra Pradesh (Kavali, Gudur, Krishnapatnam)",
    "ramnad": "Ramanathapuram, Tamil Nadu (Ramnad, Rameswaram, Paramakudi)",
    "nagapattinam": "Nagapattinam, Tamil Nadu (Nagai, Vedaranyam, Velankanni)",
    "thoothukudi": "Thoothukudi, Tamil Nadu (Tuticorin, Tiruchendur, Kovilpatti)",
    "cuddalore": "Cuddalore, Tamil Nadu (Chidambaram, Parangipettai)",
    "s24pgs": "South 24 Parganas, West Bengal (Sundarbans, Gosaba, Kakdwip, Namkhana, Sagar, Canning)",
    "n24pgs": "North 24 Parganas, West Bengal (Hingalganj, Sandeshkhali, Basirhat)",
    "pmedinipur": "Purba Medinipur, West Bengal (Contai, Kanthi, Digha, Haldia, Tamluk)",
    "kachchh": "Kachchh, Gujarat (Kutch, Bhuj, Mundra, Anjar, Mandvi)",
    "bharuch": "Bharuch, Gujarat (Broach, Jambusar, Ankleshwar)",
    "bhal": "Ahmedabad district Bhal region, Gujarat (Dholera, Dhandhuka, Bhal)",
    "jamnagar": "Jamnagar, Gujarat (Dwarka side, Jodiya)",
    "bhavnagar": "Bhavnagar, Gujarat (Mahuva, Talaja, Ghogha)",
}
CROP_IDS = {"rice": "rice or paddy", "cotton": "cotton", "jowar": "jowar or sorghum", "wheat": "wheat", "mustard": "mustard or rai"}
PROMPT = """You read what an Indian farmer said to a farm advice app and fill a form. Reply with one JSON object only, no other text.
Keys and allowed values:
"intent": what the farmer wants to do: "advice" (which crop to grow, crop advice, or telling details about their land),
  "soil_test" (book or request a soil test, an officer visit to the field, test my soil), "ask_officer" (ask or talk to an
  agriculture officer), "status" (check a reply, a request, a reference number or soil test results), "notices" (news,
  notices, announcements), "report" (report a harvest), or null if unclear.
"district": one id from this list, or null if no place in the list is named or clearly meant:
{districts}
"place_heard": any place the farmer names (village, town, city, district or state), in English letters, even if it is not in the list; else null.
"crop": the crop the farmer grows NOW, one of {crops}, or null.
"season": "kharif" for monsoon or rainy season or sowing in June to September; "rabi" for winter or dry season or sowing in October to February; or null.
"salt": "yes" if the farmer says the land is salty, turns white, has salt crust, crops die in patches from salt, or water is salty or brackish;
  "no" if the farmer says there is no salt or the land is fine; "unsure" if the farmer does not know, or says they have no soil test or no soil details;
  "card" if the farmer says they have a Soil Health Card or soil test; or null if not mentioned.
"soil_ec": the EC number from a Soil Health Card or soil test if the farmer says one, else null.
  Leave "salt" null when the farmer says nothing about salt, salty water, white soil or soil tests.
"phone": the farmer's 10 digit mobile number as digits only if they say one (numbers may be spoken as words in any language), else null.
"yes_no": "yes" if the farmer agrees or says yes, okay, sure, haan, avunu, aamam; "no" if they refuse or say no; else null.
"brackish": true if the farmer says they have brackish water, salty borewell or well water, a tidal creek, backwater or sea water
  near the field; else null.
"water_ec": the EC number of their irrigation water if they say one, else null.
Only use what the farmer actually said. Do not guess. {asked}"""


ASKED_HINTS = {"district": "which village or district their land is in", "crop": "which crop they grow now", "season": "the season",
               "salt": "whether they see salt on their land or have a Soil Health Card (if they say they do not know, salt is \"unsure\")",
               "soil": "the EC value on their Soil Health Card",
               "village": "the name of their village (put it in place_heard)", "phone": "their mobile number",
               "consent": "whether they agree that the officer can see their number and call them (yes_no)",
               "offer_soil": "whether they want an officer to visit and test their soil (yes_no)",
               "confirm_phone": "whether the mobile number read back to them is correct (yes_no); they may also say the number again",
               "question": "their question for the officer", "intent": "what they want to do"}


def _llm_extract(text: str, asked: str | None) -> dict | None:
    districts = "\n".join(f'  "{k}": {v}' for k, v in DISTRICT_HINTS.items())
    hint = (f"The farmer was just asked about: {ASKED_HINTS.get(asked, asked)}. A short answer like a single word is the answer to that question."
            if asked else "")
    sys_prompt = PROMPT.format(districts=districts, crops=", ".join(f'"{k}" ({v})' for k, v in CROP_IDS.items()), asked=hint)
    try:
        r = _client.post(f"{SARVAM}/v1/chat/completions", headers=_headers(), timeout=20.0,
                         json={"model": "sarvam-105b", "temperature": 0, "max_tokens": 600, "reasoning_effort": None,
                               "messages": [{"role": "system", "content": sys_prompt}, {"role": "user", "content": text}]})
    except httpx.HTTPError:
        return None
    if r.status_code != 200:
        return None
    content = (r.json().get("choices") or [{}])[0].get("message", {}).get("content") or ""
    start, end = content.find("{"), content.rfind("}")
    if start < 0 or end <= start:
        return None
    try:
        return json.loads(content[start:end + 1])
    except ValueError:
        return None


def _clean(raw: dict) -> dict:
    out = {}
    if raw.get("district") in DISTRICT_HINTS:
        out["district"] = raw["district"]
    if raw.get("crop") in CROP_IDS:
        out["crop"] = raw["crop"]
    if raw.get("season") in ("kharif", "rabi"):
        out["season"] = raw["season"]
    if raw.get("salt") in ("yes", "no", "unsure", "card"):
        out["salt"] = raw["salt"]
    try:
        ec = float(raw.get("soil_ec")) if raw.get("soil_ec") not in (None, "") else None
    except (TypeError, ValueError):
        ec = None
    if ec is not None and 0 <= ec <= 40:
        out["soil_ec"] = round(ec, 2)
        out["salt"] = "card"   # a card value means the farmer has a soil test
    if isinstance(raw.get("place_heard"), str) and raw["place_heard"].strip():
        out["place_heard"] = raw["place_heard"].strip()[:60]
    if raw.get("intent") in ("advice", "soil_test", "ask_officer", "status", "notices", "report"):
        out["intent"] = raw["intent"]
    digits = re.sub(r"\D", "", str(raw.get("phone") or ""))
    if len(digits) == 12 and digits.startswith("91"):
        digits = digits[2:]
    if re.fullmatch(r"[6-9]\d{9}", digits):
        out["phone"] = digits
    if raw.get("yes_no") in ("yes", "no"):
        out["yes_no"] = raw["yes_no"]
    if raw.get("brackish") is True:
        out["brackish"] = True
    try:
        wec = float(raw.get("water_ec")) if raw.get("water_ec") not in (None, "") else None
    except (TypeError, ValueError):
        wec = None
    if wec is not None and 0 < wec <= 60:
        out["water_ec"] = round(wec, 2)
    return out


def _to_english(text: str, language: str) -> str:
    if language == "en":
        return text
    try:
        r = _client.post(f"{SARVAM}/translate", headers=_headers(),
                         json={"input": text, "source_language_code": LANG_CODES[language], "target_language_code": "en-IN",
                               "model": "sarvam-translate:v1", "mode": "formal", "numerals_format": "international"})
        return r.json().get("translated_text") or "" if r.status_code == 200 else ""
    except httpx.HTTPError:
        return ""


@router.post("/understand", dependencies=[Depends(security.rate_limit("understand", 20, 60)), Depends(security.same_origin)])
def understand(req: UnderstandRequest):
    raw = _llm_extract(req.transcript, req.asked)
    if raw is not None:
        return {"fields": _clean(raw), "by": "model", "english": None}
    # Model not reachable: send an English version so the page can match keywords on it.
    return {"fields": {}, "by": "keywords", "english": _to_english(req.transcript, req.language)}


# ------------------------------------------------------------------ voice filling of the Ask an Officer and Report Harvest forms
ALL_CROPS = {"rice": "rice or paddy", "csr_rice": "salt tolerant rice such as CSR 23, CSR 27, CSR 36", "wheat": "wheat",
             "barley": "barley", "jowar": "jowar or sorghum", "mustard": "mustard or rai", "cotton": "cotton",
             "quinoa": "quinoa", "salicornia": "salicornia or samphire"}
PROBLEMS = {"salt": "salt damage", "water_shortage": "too little water or drought", "flooding": "flooding or waterlogging",
            "disease": "crop disease", "pests": "pests or insects", "low_price": "low price at the market",
            "no_buyer": "no buyer", "seed": "bad seed or seed not available"}
FORM_PROMPTS = {
    "ask": """You read what an Indian farmer said to fill a form that sends a question to the district agriculture officer.
Reply with one JSON object only. Keys (null when not said):
"district": one id from this list, or null: {districts}
"place_heard": any place the farmer names, in English letters, or null.
"crop": the crop they grow, one of {crops}, or null.
"question": the farmer's question or problem for the officer, written as they said it, in the same language, without
  their name, place or phone number; null if they did not say a question.
"phone": their 10 digit mobile number as digits only, or null.
"yes_no": "yes" if they agree or say yes, "no" if they refuse or say no, else null.
Only use what the farmer said. Do not guess. {asked}""",
    "report": """You read what an Indian farmer said to fill a harvest report form. Reply with one JSON object only.
Keys (null when not said):
"district": one id from this list, or null: {districts}
"place_heard": any place the farmer names, in English letters, or null.
"crop": the crop harvested, one of {crops}, or null.
"season": "kharif" for monsoon or rainy season, "rabi" for winter or dry season, or null.
"year": the year of the harvest as a 4 digit number, or null.
"yield_q_acre": harvest in quintals per acre. If they give kilograms per acre divide by 100. If they give total quintals
  and the number of acres, divide total by acres. If they give bags, use null. Else null.
"problems": a list of the problems they had, using only these ids: {problems}; empty list if none said.
"yes_no": "yes" if they agree or say yes, "no" if they say no, else null.
Only use what the farmer said. Do not guess. {asked}""",
}


def _form_extract(form: str, text: str, asked: str | None) -> dict | None:
    districts = "\n".join(f'  "{k}": {v}' for k, v in DISTRICT_HINTS.items())
    crops = ", ".join(f'"{k}" ({v})' for k, v in (CROP_IDS if form == "ask" else ALL_CROPS).items())
    hint = f"The farmer was just asked about: {asked}. A short answer is the answer to that question." if asked else ""
    sys_prompt = (FORM_PROMPTS[form].replace("{districts}", districts).replace("{crops}", crops)
                  .replace("{problems}", ", ".join(f'"{k}" ({v})' for k, v in PROBLEMS.items())).replace("{asked}", hint))
    try:
        r = _client.post(f"{SARVAM}/v1/chat/completions", headers=_headers(), timeout=20.0,
                         json={"model": "sarvam-105b", "temperature": 0, "max_tokens": 700, "reasoning_effort": None,
                               "messages": [{"role": "system", "content": sys_prompt}, {"role": "user", "content": text}]})
    except httpx.HTTPError:
        return None
    if r.status_code != 200:
        return None
    content = (r.json().get("choices") or [{}])[0].get("message", {}).get("content") or ""
    a, b = content.find("{"), content.rfind("}")
    try:
        return json.loads(content[a:b + 1]) if a >= 0 and b > a else None
    except ValueError:
        return None


def _clean_form(form: str, raw: dict) -> dict:
    base = _clean({k: raw.get(k) for k in ("district", "place_heard", "phone", "yes_no")})
    out = {k: v for k, v in base.items() if k in ("district", "place_heard", "phone", "yes_no")}
    crops = CROP_IDS if form == "ask" else ALL_CROPS
    if raw.get("crop") in crops:
        out["crop"] = raw["crop"]
    if form == "ask":
        q = raw.get("question")
        if isinstance(q, str) and len(q.strip()) >= 3:
            out["question"] = clean_question(q)
    else:
        if raw.get("season") in ("kharif", "rabi"):
            out["season"] = raw["season"]
        try:
            y = int(raw.get("year")) if raw.get("year") not in (None, "") else None
        except (TypeError, ValueError):
            y = None
        if y is not None and 2015 <= y <= time.localtime().tm_year + 1:
            out["year"] = y
        try:
            q = float(raw.get("yield_q_acre")) if raw.get("yield_q_acre") not in (None, "") else None
        except (TypeError, ValueError):
            q = None
        if q is not None and 0 < q <= 500:
            out["yield_q_acre"] = round(q, 1)
        probs = raw.get("problems") if isinstance(raw.get("problems"), list) else []
        out["problems"] = [p for p in dict.fromkeys(probs) if p in PROBLEMS]
    return out


def clean_question(q: str) -> str:
    from app.schemas import clean_text
    return clean_text(q.strip())[:1000]


@router.post("/form", dependencies=[Depends(security.rate_limit("formfill", 30, 60)), Depends(security.same_origin)])
def form_fill(req: FormFillRequest):
    raw = _form_extract(req.form, req.transcript, req.asked)
    if raw is None:
        raise HTTPException(status_code=503, detail="Voice service is busy. Fill the form by hand.")
    return {"fields": _clean_form(req.form, raw)}
