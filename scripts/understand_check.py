"""Accuracy check for reading farm details from speech (Sarvam sarvam-105b), across languages.
Run: python scripts/understand_check.py"""
import sys
import time
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
from app.routes import voice  # noqa: E402

CASES = [
    ("నేను బందరు దగ్గర రైతును, వానాకాలంలో వరి వేస్తాను, నేల తెల్లగా అవుతుంది", None, dict(district="krishna", crop="rice", season="kharif", salt="yes")),
    ("मैं भरूच से हूँ, खरीफ में कपास उगाता हूँ, जमीन में नमक नहीं है", None, dict(district="bharuch", crop="cotton", season="kharif", salt="no")),
    ("I farm near Kakinada and grow paddy in the winter, my soil health card says 1.8", None, dict(district="egodavari", crop="rice", season="rabi", salt="card", soil_ec=1.8)),
    ("মি कच्छ मधून आहे, गहू लावतो, जमीन खारट आहे".replace("মি", "मी"), None, dict(district="kachchh", crop="wheat", salt="yes")),
    ("I live in Pune and grow wheat", None, dict(crop="wheat")),
    ("আমি গোসাবায় থাকি, শীতকালে ধান চাষ করি, জমিতে নোনা জল ঢোকে", None, dict(district="s24pgs", crop="rice", season="rabi", salt="yes")),
    ("நான் ராமநாதபுரம் விவசாயி, மழைக்காலத்தில் நெல் போடுவேன், நிலத்தில் உப்பு இல்லை", None, dict(district="ramnad", crop="rice", season="kharif", salt="no")),
    ("હું ભાવનગર પાસે મહુવામાં ખેતી કરું છું, શિયાળામાં ઘઉં વાવું છું", None, dict(district="bhavnagar", crop="wheat", season="rabi")),
    ("ನಾನು ನೆಲ್ಲೂರಿನ ರೈತ, ಭತ್ತ ಬೆಳೆಯುತ್ತೇನೆ", None, dict(district="nellore", crop="rice")),
    ("ഞാൻ ഒംഗോളിൽ നിന്നാണ്, ജൂണിൽ പരുത്തി വിതയ്ക്കും", None, dict(district="prakasam", crop="cotton", season="kharif")),
    ("ਮੈਂ ਕੱਛ ਤੋਂ ਹਾਂ ਅਤੇ ਸਰ੍ਹੋਂ ਉਗਾਉਂਦਾ ਹਾਂ", None, dict(district="kachchh", crop="mustard")),
    ("ମୁଁ କଣ୍ଟାଇ ପାଖରେ ଧାନ ଚାଷ କରେ, ମାଟି ଲୁଣିଆ", None, dict(district="pmedinipur", crop="rice", salt="yes")),
    ("Bhimavaram", "district", dict(district="wgodavari")),
    ("ఖరీఫ్", "season", dict(season="kharif")),
    ("जानता नहीं", "salt", dict(salt="unsure")),
    ("हाँ, सफेद परत दिखती है", "salt", dict(salt="yes")),
    ("two point five", "soil", dict(salt="card", soil_ec=2.5)),
    ("సోయిల్ హెల్త్ కార్డు ఉంది, ఈసీ 3.2", None, dict(salt="card", soil_ec=3.2)),
    ("We sow in November, sorghum, near Tuticorin", None, dict(district="thoothukudi", crop="jowar", season="rabi")),
    ("My village is in Dholera, I grow cotton, the soil has salt", None, dict(district="bhal", crop="cotton", salt="yes")),
]
KEYS = ("district", "crop", "season", "salt", "soil_ec")

ok = total = 0
t0 = time.time()
for text, asked, want in CASES:
    got = voice._clean(voice._llm_extract(text, asked) or {})
    bad = [k for k in KEYS if got.get(k) != want.get(k)]
    total += len(KEYS)
    ok += len(KEYS) - len(bad)
    print("OK " if not bad else "BAD", {k: got.get(k) for k in KEYS if got.get(k) is not None or want.get(k) is not None}, "" if not bad else f"want {want}", "<-", text[:40])
print(f"fields right: {ok}/{total} ({100 * ok / total:.1f}%), sentences: {len(CASES)}, time {time.time() - t0:.1f}s")
