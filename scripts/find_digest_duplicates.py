"""List yearly-digest letter passages (jw-letters-YYYY) that duplicate the
individual letters (jw-letter-YYYY-NN-...).

Both copies were served in search and /random. Overlap is measured on 5-word
shingles of 3+-letter words (tolerant of the two transcriptions' OCR
differences). A digest passage with >= 80% of its shingles found in the
individual letters is a duplicate; below that it carries text found nowhere
else (e.g. 1750 'To Amicus Veritatis', 1758 'To a Gentleman at Bristol',
1765 remarks on astronomy) and stays served.

2026-12-09: 2,681 of 2,719 digest passages are duplicates.
Writes metadata/letters-digest-duplicates.txt, read by web_app.py at startup.
Re-run after any re-chunk of the letters.
"""
import json, re
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
THRESHOLD = 0.8


def shingles(text, k=5):
    w = re.findall(r"[a-z]{3,}", text.lower())
    return {" ".join(w[i:i + k]) for i in range(max(0, len(w) - k + 1))}


digest, indiv = [], set()
with open(ROOT / "chunked" / "cleaned_passages.jsonl") as f:
    for line in f:
        p = json.loads(line)
        if p["source_type"] != "letter":
            continue
        if re.fullmatch(r"jw-letters-\d{4}[ab]?", p["source_id"]):
            digest.append(p)
        else:
            indiv |= shingles(p["text"])

dups = []
for p in digest:
    s = shingles(p["text"])
    if s and len(s & indiv) / len(s) >= THRESHOLD:
        dups.append(p["id"])

out = ROOT / "metadata" / "letters-digest-duplicates.txt"
out.write_text("\n".join(dups) + "\n")
print(f"{len(dups)} of {len(digest)} digest passages duplicate individual letters -> {out.relative_to(ROOT)}")
