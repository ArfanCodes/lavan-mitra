"""Quick check that the data.gov.in and Sarvam keys work, with timings."""
import base64, json, sys, time
import httpx

env = dict(l.strip().split("=", 1) for l in open(".env") if "=" in l)
H = {"api-subscription-key": env["SARVAM_API_KEY"]}

def sarvam():
    audio = None
    for model in ["bulbul:v3", "bulbul:v4-flash"]:
        t = time.time()
        r = httpx.post("https://api.sarvam.ai/text-to-speech", headers=H, timeout=60,
                       json={"text": "మీ భూమికి ఉత్తమ పంట ఉప్పు తట్టుకునే వరి.", "language_code": "te-IN",
                             "model": model, "output_audio_codec": "mp3", "speech_sample_rate": 24000})
        ok = r.status_code == 200
        print("tts", model, r.status_code, f"{time.time()-t:.2f}s", "" if ok else r.text[:200])
        if ok and audio is None:
            audio = base64.b64decode(r.json()["audios"][0])
    if audio:
        t = time.time()
        r = httpx.post("https://api.sarvam.ai/speech-to-text", headers=H, timeout=60,
                       files={"file": ("a.mp3", audio, "audio/mpeg")},
                       data={"model": "saaras:v4", "language_code": "unknown"})
        print("stt", r.status_code, f"{time.time()-t:.2f}s", r.text[:250])

def datagov():
    t = time.time()
    try:
        r = httpx.get("https://api.data.gov.in/resource/9ef84268-d588-465a-a308-a864a43d0070",
                      params={"api-key": env["DATA_GOV_API_KEY"], "format": "json", "limit": "2"}, timeout=90)
        j = r.json()
        print("datagov", r.status_code, f"{time.time()-t:.2f}s", "total:", j.get("total"), "updated:", j.get("updated_date"))
        print(json.dumps(j.get("records", [])[:2])[:500])
    except Exception as e:
        print("datagov error", type(e).__name__, f"{time.time()-t:.2f}s")

if __name__ == "__main__":
    which = sys.argv[1] if len(sys.argv) > 1 else "all"
    if which in ("all", "sarvam"): sarvam()
    if which in ("all", "datagov"): datagov()
