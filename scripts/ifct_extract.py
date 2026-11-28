"""Find cereal and oilseed rows in IFCT 2017 PDF and print surrounding text for verification."""
import re, sys
from pypdf import PdfReader
r = PdfReader(sys.argv[1])
targets = ["Rice, raw, milled", "Barley", "Jowar", "Wheat flour", "Wheat, whole", "Quinoa", "Mustard seeds", "Bajra"]
for i, page in enumerate(r.pages):
    try: t = page.extract_text() or ""
    except Exception: continue
    for tg in targets:
        if tg.lower() in t.lower():
            for line in t.splitlines():
                if tg.lower() in line.lower():
                    print(f"p{i+1} | {line[:220]}")
