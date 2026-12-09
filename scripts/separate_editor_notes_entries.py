"""Second pass of separate_editor_notes.py for chunked/journal_by_entry.jsonl.

journal_by_entry is built from cleaned/john-wesley/journal-*.txt through
clean_text(), so Curnock's notes sit inline there too, with no bracket
positions to walk. Using the notes already identified in cleaned_passages.jsonl
(editor_notes on Curnock journal passages, 4+ words), find each note's cleaned
rendering in an entry and lift it out the same way. Run after
separate_editor_notes.py.
"""
import json, re, shutil, sys  # noqa: F401
from collections import Counter
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path[:0] = [str(ROOT), str(ROOT / "scripts")]
from ocr_cleaning import clean_text  # noqa: E402
from separate_editor_notes import token_pattern, cut  # noqa: E402

PASS = ROOT / "chunked" / "cleaned_passages.jsonl"
ENT = ROOT / "chunked" / "journal_by_entry.jsonl"

notes = {}
for line in open(PASS):
    p = json.loads(line)
    if p["source_type"] == "journal":
        for n in p.get("editor_notes", []):
            if len(n["text"].split()) >= 4:
                notes.setdefault(clean_text(n["text"]).strip(), n)
pats = [(token_pattern(k), n) for k, n in notes.items() if k]
print(len(pats), "Curnock notes to look for")

stats, rows = Counter(), []
SRC = ENT.with_name("journal_by_entry.jsonl.bak-pre-editor-notes")
for line in open(SRC if SRC.exists() else ENT):
    rec = json.loads(line)
    rec.pop("editor_notes", None)
    text, found = rec["text"], []
    for pat, n in pats:
        m = pat.search(text)
        if m:
            found.append((m.start(), m.end(), n))
    found.sort(key=lambda x: x[0])
    out, shift, enotes, last_end = text, 0, [], -1
    for s, e, n in found:
        if s < last_end:
            continue  # overlapping hit; keep the first
        new, at = cut(out, s - shift, e - shift)
        shift += len(out) - len(new)
        out = new
        last_end = e
        enotes.append({"editor": "editor", "kind": n["kind"], "text": n["text"], "at": at})
    if enotes:
        for i, n in enumerate(enotes, 1):
            n["n"] = i
        rec["text"], rec["editor_notes"] = out, enotes
        rec["word_count"] = len(out.split())
        stats["entries changed"] += 1
        stats["notes lifted"] += len(enotes)
    rows.append(rec)
print(dict(stats))
if "--dry-run" in sys.argv:
    sys.exit()
bak = ENT.with_name("journal_by_entry.jsonl.bak-pre-editor-notes")
if not bak.exists():
    shutil.copy2(ENT, bak)
with open(ENT, "w") as f:
    for r in rows:
        f.write(json.dumps(r, ensure_ascii=False) + "\n")
print("wrote", ENT)
