"""Move editors' bracketed notes out of the served Wesley text.

ocr_cleaning.STRIP_SYMBOLS_RE drops '[' and ']' but keeps their contents, so in
chunked/cleaned_passages.jsonl Telford's/Curnock's/etc. notes read as Wesley.
This script works on the SERVED text in place (a rebuild from passages.jsonl
would not reproduce ~1,800 passages, see audits/EDITORIAL-BRACKETS.md):

  for each passage, walk its brackets in passages.jsonl in order; for each
  span classed note/ref, find its cleaned rendering in the served text after
  the previous cut, cut it, and record
      editor_notes: [{"n", "editor", "kind", "text", "at"}]
  where "at" is the character offset in the NEW text where the note was
  anchored. 'drop' spans (running heads, page markers) are cut, not recorded.
  supply/keep spans are left alone.

Classes come from scripts/classify_brackets.py, overridden for the 2,300
weak-rule spans by audits/risky-verdicts-*.tsv (EDITOR->note, WESLEY->keep,
SUPPLY->supply). A risky span with no verdict is left in place (held).

Anything that cannot be located is left in the text and written to
audits/editor-notes-unmatched.tsv. Nothing is guessed.

    python3 scripts/separate_editor_notes.py --dry-run
    python3 scripts/separate_editor_notes.py            # writes, keeps .bak
"""
import argparse, csv, glob, json, re, shutil, sys
from collections import Counter
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT)); sys.path.insert(0, str(ROOT / "scripts"))
from ocr_cleaning import clean_text  # noqa: E402
from clean_editorial_artifacts import clean as ed_clean  # noqa: E402
from classify_brackets import BR, classify, editor_for  # noqa: E402

SERVED = Path(__import__("os").environ.get("SERVED_PATH", ROOT / "chunked" / "cleaned_passages.jsonl"))
RAW = ROOT / "chunked" / "passages.jsonl"
VERDICT = {"EDITOR": "note", "WESLEY": "keep", "SUPPLY": "supply"}


def load_verdicts():
    risky = set()
    with open(ROOT / "audits" / "brackets-risky.tsv") as f:
        for r in csv.reader(f, delimiter="\t"):
            risky.add(f"{r[0]}#{r[1]}")
    v = {}
    for path in sorted(glob.glob(str(ROOT / "audits" / "risky-verdicts-*.tsv"))):
        with open(path) as f:
            for r in csv.DictReader(f, delimiter="\t"):
                verdict = (r.get("verdict") or "").strip().upper()
                if verdict in VERDICT:
                    v[r["key"]] = VERDICT[verdict]
    # hand overrides after the agent pass (dateline policy, cross-batch disagreements)
    ov = ROOT / "audits" / "risky-overrides.tsv"
    if ov.exists():
        with open(ov) as f:
            for r in csv.DictReader(f, delimiter="\t"):
                v[r["key"]] = VERDICT[r["verdict"].strip().upper()]
    return risky, v


def token_pattern(s):
    toks = s.split()
    if not toks:
        return None
    return re.compile(r"\s*".join(re.escape(t) for t in toks))


def needles(inner):
    a = clean_text(inner).strip()
    b = ed_clean(a, Counter()).strip()
    out = []
    for n in (a, b):
        if n and n not in out:
            out.append(n)
    return out


def norm(s):
    return " ".join(s.split())


def cut(text, s, e):
    left, right = text[:s].rstrip(" "), text[e:].lstrip(" ")
    if left and right and not re.match(r"[.,;:!?)\]'\"]", right):
        return left + " " + right, len(left) + 1
    return left + right, len(left)


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--dry-run", action="store_true")
    args = ap.parse_args()

    risky, verdicts = load_verdicts()
    raw = {}
    with open(RAW) as f:
        for line in f:
            p = json.loads(line)
            raw[p["id"]] = p

    stats = Counter()
    unmatched = []
    out_rows = []
    with open(SERVED) as f:
        for line in f:
            rec = json.loads(line)
            src = raw.get(rec["id"])
            rec.pop("editor_notes", None)
            if not src:
                out_rows.append(rec); continue
            text, cursor, notes = rec["text"], 0, []
            raw_len = max(1, len(src["text"]))
            for i, m in enumerate(BR.finditer(src["text"])):
                key = f"{rec['id']}#{i}"
                cls, _ = classify(src, m.group(1))
                if key in risky:
                    if key not in verdicts:
                        stats["held (no verdict)"] += 1; continue
                    cls = verdicts[key]
                if cls not in ("note", "ref", "drop"):
                    stats[f"left in text ({cls})"] += 1; continue
                inner = m.group(1)
                cands = needles(inner)
                if not cands:
                    # already removed by an earlier cleaner; nothing to cut
                    if cls != "drop":
                        notes.append({"editor": editor_for(src), "kind": cls,
                                      "text": norm(inner), "at": cursor})
                    stats[f"{cls}: already gone"] += 1; continue
                short = len(cands[0].split()) < 3
                expected = int(m.start() / raw_len * len(text))
                hit = None
                for n in cands:
                    pat = token_pattern(n)
                    for mm in pat.finditer(text, cursor):
                        if short and abs(mm.start() - expected) > 400:
                            continue
                        # whole-token boundaries only for short needles; longer
                        # notes are often glued to the neighbouring word
                        # ("West Street[On the same…" -> "West StreetOn the same…")
                        if short and mm.start() > 0 and text[mm.start() - 1].isalnum() and n[0].isalnum():
                            continue
                        if short and mm.end() < len(text) and text[mm.end()].isalnum() and n[-1].isalnum():
                            continue
                        hit = mm; break
                    if hit:
                        break
                if not hit:
                    unmatched.append([rec["id"], i, cls, norm(inner)[:200]])
                    stats[f"{cls}: UNMATCHED (left in text)"] += 1; continue
                text, at = cut(text, hit.start(), hit.end())
                cursor = at
                if cls != "drop":
                    notes.append({"editor": editor_for(src), "kind": cls,
                                  "text": norm(inner), "at": at})
                stats[f"{cls}: cut"] += 1
            if text != rec["text"] or notes:
                stats["passages changed"] += 1
                rec["text"] = text
                rec["word_count"] = len(text.split())
            if notes:
                for n, note in enumerate(notes, 1):
                    note["n"] = n
                rec["editor_notes"] = notes
            out_rows.append(rec)

    for k, v in sorted(stats.items()):
        print(f"{v:7}  {k}")
    with open(ROOT / "audits" / "editor-notes-unmatched.tsv", "w", newline="") as f:
        w = csv.writer(f, delimiter="\t")
        w.writerow(["passage_id", "span_index", "class", "span"])
        w.writerows(unmatched)
    if args.dry_run:
        print("[dry run] nothing written"); return
    bak = SERVED.with_name("cleaned_passages.jsonl.bak-pre-editor-notes")
    if not bak.exists():
        shutil.copy2(SERVED, bak)
    tmp = SERVED.with_suffix(".jsonl.tmp")
    with open(tmp, "w") as f:
        for rec in out_rows:
            f.write(json.dumps(rec, ensure_ascii=False) + "\n")
    tmp.replace(SERVED)
    print(f"wrote {SERVED} (backup {bak.name})")


if __name__ == "__main__":
    main()
