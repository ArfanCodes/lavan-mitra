import sys, re
from pypdf import PdfReader
r = PdfReader(sys.argv[1])
want = re.compile(r"(Table\s*[0-9.()a-z]+).{0,120}(Rice|Wheat|Jowar|Barley|Cotton|Rapeseed|Bajra)", re.I)
for i, p in enumerate(r.pages):
    try: t = p.extract_text() or ""
    except Exception: continue
    head = " ".join(t.split())[:260]
    if want.search(head) and ("State" in head or "state" in head):
        print(f"p{i+1}: {head[:220]}")
