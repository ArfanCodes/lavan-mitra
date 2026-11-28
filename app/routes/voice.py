"""Voice and translation through Sarvam AI. The key stays on the server.
Speech is cached on disk by a hash of (language, text) so repeated phrases play instantly.
The AI only listens, translates and speaks; it never produces advice or numbers."""
from __future__ import annotations

import hashlib
import json
import threading
import time

import httpx
from fastapi import APIRouter, Depends, File, Form, HTTPException, UploadFile
from fastapi.responses import Response

from app import config, security
from app.schemas import TranslateRequest, TTSRequest

router = APIRouter(prefix="/api/voice")
SARVAM = "https://api.sarvam.ai"
LANG_CODES = {"te": "te-IN", "ta": "ta-IN", "bn": "bn-IN", "gu": "gu-IN", "hi": "hi-IN", "en": "en-IN"}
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
