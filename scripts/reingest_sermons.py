#!/usr/bin/env python3
"""Re-ingest specific sermons into the serving corpus by SPLICING, never rebuilding.

Why splice: chunked/cleaned_passages.jsonl (the file web_app.py serves) carries later fixes
(editor notes, Telford year-intros, 2026-12-09) that a clean_corpus.py rebuild from
passages.jsonl would undo, and metadata/scripture-index.json carries the Sept notes-feed.
So this touches ONLY the passages of the named source_ids, in four files:
  chunked/passages.jsonl, chunked/cleaned_passages.jsonl,
  metadata/scripture-index.json, metadata/scripture-references.csv

Recipe per sermon = the July 2026 swap's: process_corpus.clean_text -> chunk_text (author,
title, type, year, source_url all copied from the sermon's existing passages; source_id
UNCHANGED) -> tag_passages.analyze_passage themes. The cleaned file also applies
ocr_cleaning.clean_text, as clean_corpus.py does.

Usage:  python3 scripts/reingest_sermons.py --jackson 16 26 39 ... [--dry-run]
Backups (*.bak-pre-sermon-repair-<date>) are written first; run `check_sentinels.py` after.
"""
import argparse, csv, hashlib, json, re, shutil, sys
from datetime import date
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))
from process_corpus import clean_text, chunk_text            # noqa: E402
from tag_passages import analyze_passage                      # noqa: E402
from ocr_cleaning import clean_text as ocr_clean              # noqa: E402
from extract_scripture_references import extract_scripture_references  # noqa: E402

TAG = f".bak-pre-sermon-repair-{date.today()}"
FILES = {"passages": ROOT / "chunked/passages.jsonl", "cleaned": ROOT / "chunked/cleaned_passages.jsonl",
         "index": ROOT / "metadata/scripture-index.json", "refs": ROOT / "metadata/scripture-references.csv"}


def targets(jackson):
    man = {r["jackson_num"]: r for r in csv.DictReader(open(ROOT / "metadata/sermon-reextraction-manifest.csv"))}
    num = {r["jackson_running"]: r for r in csv.DictReader(open(ROOT / "metadata/sermon-numbering.csv"))}
    out = {}
    for j in jackson:
        # the id the corpus actually serves (e.g. jw-means-of-grace); sermons outside the 137-pool
        # (misattributed ones such as 138) fall back to the manifest, whose ids are right for them
        sid = num[str(j)]["source_id"] if str(j) in num else man[str(j)]["source_id"]
        out[sid] = ROOT / "raw/john-wesley" / man[str(j)]["local_file"]
    return out


def read_lines(path):
    return [l for l in open(path, encoding="utf-8").read().split("\n") if l.strip()]


def build(tgts, old_meta, ocr):
    new = {}
    for sid, f in tgts.items():
        m = old_meta[sid]
        ps = chunk_text(clean_text(f.read_text()), sid, m["author"], m["source_title"], m["source_type"],
                        m["year"], m["source_url"])
        for p in ps:
            t = analyze_passage(p["text"])
            if t: p["themes"] = t
            if ocr:
                p["text"] = ocr_clean(p["text"]); p["word_count"] = len(p["text"].split())
        new[sid] = ps
    return new


def splice(path, tgts, new):
    out, done, seen_closed = [], set(), set()
    for line in read_lines(path):
        sid = json.loads(line).get("source_id")
        if sid in tgts:
            assert sid not in seen_closed, f"{sid} passages not contiguous in {path.name}"
            if sid not in done:
                out += [json.dumps(p, ensure_ascii=False) for p in new[sid]]; done.add(sid)
            continue
        seen_closed |= done
        out.append(line)
    assert done == set(tgts), f"not found in {path.name}: {set(tgts) - done}"
    return out


def update_scripture(tgts, old_ids, new_clean):
    # scripture index + references: drop the old passage ids, add refs from the NEW cleaned text
    old_set = {i for v in old_ids.values() for i in v}
    idx = json.load(open(FILES["index"]))
    for book in list(idx):
        for ch in list(idx[book]):
            idx[book][ch] = [e for e in idx[book][ch] if e["passage_id"] not in old_set]
            if not idx[book][ch]: del idx[book][ch]
        if not idx[book]: del idx[book]
    rows_new = []
    for sid in tgts:
        for p in new_clean[sid]:
            for r in extract_scripture_references(p["text"]):
                v = (f"{r['verse_start']}-{r['verse_end']}" if r["verse_start"] != r["verse_end"] else str(r["verse_start"]))
                idx.setdefault(r["book"], {}).setdefault(str(r["chapter"]), []).append(
                    {"passage_id": p["id"], "source_title": p["source_title"], "author": p["author"], "verses": v})
                rows_new.append({"passage_id": p["id"], "reference": r["full_reference"], "book": r["book"],
                                 "chapter": r["chapter"], "verse_start": r["verse_start"], "verse_end": r["verse_end"],
                                 "source_title": p["source_title"], "author": p["author"]})
    open(FILES["index"], "w").write(json.dumps(idx, indent=2))
    with open(FILES["refs"], newline="") as fh:
        rd = csv.DictReader(fh); cols = rd.fieldnames; rows = [r for r in rd if r["passage_id"] not in old_set]
    rows += rows_new
    with open(FILES["refs"], "w", newline="") as fh:
        w = csv.DictWriter(fh, fieldnames=cols); w.writeheader(); w.writerows(rows)
    print(f"scripture index/refs updated: refs +{len(rows_new)}")


def main():
    ap = argparse.ArgumentParser(); ap.add_argument("--jackson", type=int, nargs="+", required=True)
    ap.add_argument("--dry-run", action="store_true")
    ap.add_argument("--index-only", action="store_true",
                    help="passages already spliced: rebuild index+refs from the *.bak-pre-sermon-repair backups")
    a = ap.parse_args()
    tgts = targets(a.jackson)
    old_meta, old_ids = {}, {}
    for line in read_lines(FILES["passages"]):
        d = json.loads(line)
        if d["source_id"] in tgts:
            old_meta.setdefault(d["source_id"], d); old_ids.setdefault(d["source_id"], []).append(d["id"])
    assert set(old_meta) == set(tgts), f"no existing passages for {set(tgts) - set(old_meta)}"
    if a.index_only:                                  # old ids from the backup, new passages from the live file
        old_ids = {}
        for line in read_lines(str(FILES["passages"]) + TAG):
            d = json.loads(line)
            if d["source_id"] in tgts: old_ids.setdefault(d["source_id"], []).append(d["id"])
        new_clean = {sid: [json.loads(l) for l in read_lines(FILES["cleaned"]) if json.loads(l)["source_id"] == sid] for sid in tgts}
        FILES["index"], FILES["refs"] = FILES["index"], FILES["refs"]
        shutil.copy2(str(FILES["index"]) + TAG, FILES["index"]); shutil.copy2(str(FILES["refs"]) + TAG, FILES["refs"])
        update_scripture(tgts, old_ids, new_clean); return
    new_raw, new_clean = build(tgts, old_meta, False), build(tgts, old_meta, True)

    before = {}
    for k in ("passages", "cleaned"):
        before[k] = [l for l in read_lines(FILES[k]) if json.loads(l)["source_id"] not in tgts]
    print(f"{'sermon':<22}{'old ¶':>6}{'new ¶':>6}  words old->new")
    for sid in tgts:
        ow = sum(json.loads(l)["word_count"] for l in read_lines(FILES["cleaned"]) if json.loads(l)["source_id"] == sid)
        print(f"{sid:<22}{len(old_ids[sid]):>6}{len(new_clean[sid]):>6}  {ow} -> {sum(p['word_count'] for p in new_clean[sid])}")
    if a.dry_run: return
    for k, p in FILES.items(): shutil.copy2(p, str(p) + TAG)

    for k, new in (("passages", new_raw), ("cleaned", new_clean)):
        lines = splice(FILES[k], tgts, new)
        open(FILES[k], "w", encoding="utf-8").write("\n".join(lines) + "\n")
        assert [l for l in lines if json.loads(l)["source_id"] not in tgts] == before[k], f"{k}: other lines changed"

    update_scripture(tgts, old_ids, new_clean)
    print(f"spliced {len(tgts)} sermons; backups: *{TAG}")


if __name__ == "__main__":
    main()
