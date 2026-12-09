"""Move Telford's year introductions out of the yearly-digest letter files.

Telford opens some years with a chronology and commentary ("Rigging-loft rented
for Methodist preaching in New York. Mar. 30. Wesley visits Ireland...") or a
chapter title ("THREE CROWDED YEARS JANUARY 6, 1780, To MARCH 12, 1780"). The
digest files carry that text at the head of their first passage, served as a
Wesley letter. Each opening below runs exactly up to the first letter heading;
it becomes an editor's note at offset 0 (same shape as
scripts/separate_editor_notes.py). Idempotent: a passage whose text no longer
starts with its listed opening is left alone.

Run after separate_editor_notes.py.
"""
import json, shutil
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
SERVED = ROOT / "chunked" / "cleaned_passages.jsonl"
EDITOR = "John Telford (ed., 1931)"

# passage id -> the letter heading that ends Telford's opening
FIRST_LETTER = {
    "jw-letters-1767-000": "To Ann Foard LONDON, January 15, 1767.",
    "jw-letters-1770-000": "To Mrs. Crosby LONDON, January 1, 1770.",
    "jw-letters-1772-000": "To Philothea Briggs LONDON, January 5, 1772.",
    "jw-letters-1780a-000": "To Mr. 1 DEAR BROTHER,",
    "jw-letters-1786a-000": "To Rev. Mr. Root 1 LONDON, January 2, 1786.",
}

rows, changed = [], 0
for line in open(SERVED):
    p = json.loads(line)
    head = FIRST_LETTER.get(p["id"])
    if head:
        i = p["text"].find(head)
        if i > 0:
            intro = " ".join(p["text"][:i].split())
            notes = p.get("editor_notes") or []
            for n in notes:
                n["at"] = max(0, n["at"] - i)
                n["n"] += 1
            notes.insert(0, {"editor": EDITOR, "kind": "note",
                             "text": f"[Telford's introduction to the year] {intro}",
                             "at": 0, "n": 1})
            p["text"] = p["text"][i:]
            p["word_count"] = len(p["text"].split())
            p["editor_notes"] = notes
            changed += 1
            print(f"{p['id']}: lifted {len(intro.split())} words")
    rows.append(p)

if changed:
    bak = SERVED.with_name("cleaned_passages.jsonl.bak-pre-year-intros")
    if not bak.exists():
        shutil.copy2(SERVED, bak)
    with open(SERVED, "w") as f:
        for r in rows:
            f.write(json.dumps(r, ensure_ascii=False) + "\n")
print(f"{changed} passages changed")
