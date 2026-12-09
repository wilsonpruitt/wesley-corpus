#!/usr/bin/env python3
"""Phase 0 of the open reading layer (plans/2026-09-06-open-reading-layer.md).

Builds metadata/works.jsonl: one record per WORK, grouping the existing
per-passage cleaned_passages.jsonl by source_id and assigning each work a
stable, human-legible slug. Read-only against chunked/cleaned_passages.jsonl —
nothing here mutates the serving file.

Also writes metadata/work-titles.csv (source_id -> slug -> title, so a later
title edit is a registry update, never a re-slug) and, with --check, verifies
the Phase 0 exit gate: every passage belongs to exactly one work, every work
has >=1 passage, and every slug is unique.
"""
import argparse
import csv
import json
import re
import sys
from collections import defaultdict
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
PASSAGES_PATH = ROOT / "chunked" / "cleaned_passages.jsonl"
JOURNAL_ENTRIES_PATH = ROOT / "chunked" / "journal_by_entry.jsonl"  # Phase 2
NOTES_CHAPTERS_PATH = ROOT / "chunked" / "notes_by_chapter.jsonl"  # Phase 3
HYMNS_1780_PATH = ROOT / "chunked" / "hymns_1780_by_number.jsonl"  # Phase 4
NOISE_PATH = ROOT / "metadata" / "noise-report.csv"
SERMON_NUMBERING_PATH = ROOT / "metadata" / "sermon-numbering.csv"  # Phase 1, build_sermon_numbering.py
SERMON_MISATTRIBUTED_PATH = ROOT / "metadata" / "sermon-misattributed.csv"  # Phase 1
WORKS_OUT = ROOT / "metadata" / "works.jsonl"
TITLES_OUT = ROOT / "metadata" / "work-titles.csv"

# Old whole-source placeholders these Phase 2-4 outputs replace outright —
# skipped in the main per-source_id loop below so they don't also get a
# (much coarser) placeholder work built from cleaned_passages.jsonl.
JOURNAL_SOURCE_IDS_REPLACED = {
    "jw-journal-vol1-3", "jw-journal-vol4-7", "jw-journal-1760-to-1773",
    "jw-journal-1773-to-1776", "jw-journal-vol4-part09-section01",
    "jw-journal-vol4-part09-section02", "jw-journal-vol4-part10-section01",
    "jw-journal-vol4-part10-section02", "jw-journal-vol4-part11-section01",
    "jw-journal-vol4-part11-section02", "jw-journal-vol4-part12-section01",
    "jw-journal-vol4-part12-section02", "jw-journal-vol4-part12-section03",
    "jw-journal-vol4-part12-section04", "jw-journal-vol4-part13",
}
NOTES_SOURCE_IDS_REPLACED = {"jw-notes-nt", "jw-notes-on-old-testament"}
HYMNS_1780_SOURCE_ID_REPLACED = "cw-hymns-1780"

QUALITY_THRESHOLD = 0.05  # provisional; plan decision #1 sets the real gate

LETTER_INDIV_RE = re.compile(r"^jw-letter-(\d{4}[ab]?)-(\d+)-(.+)$")
LETTER_BULK_RE = re.compile(r"^jw-letters-(\d{4}[ab]?)$")
CW_HYMN_INDIV_RE = re.compile(r"^cw-(\d{3})-(.+)$")
CW_SERMON_RE = re.compile(r"^cw-sermon-(\w+)$")

# jw-sermon-cw1816-xiii duplicates Bicentennial 109 (Jackson running 127,
# "The Trouble and Rest of Good Men"), found bundled in the 1816 Charles
# Wesley memoir volume under a different edition. See Phase 1 notes.
KNOWN_SERMON_DUPLICATES = {"jw-sermon-cw1816-xiii": "jw/sermons/109"}

# Eight CW hymn stubs were ingested as the bare placeholder "Paste hymn text
# here" (raw/charles-wesley/<slug>.txt never filled in). Each hymn is already
# in the corpus, so the stub redirects to that copy rather than holding a
# second one (one text, one home). Found 2026-12-09.
KNOWN_CW_PLACEHOLDERS = {
    "cw-and-can-it-be": "cw/hymns/1780/185",
    "cw-o-thou-who-camest-from-above": "cw/hymns/1780/300",
    "cw-a-hymn-for-christmas-day": "cw/hymns/misc/045-hymn-for-christmas-day",
    "cw-and-are-we-yet-alive": "cw/hymns/1780/449",
    "cw-captain-of-israels-host": "cw/hymns/1780/299",
    "cw-come-let-us-use-the-grace-divine": "cw/hymns/1780/501",
    "cw-thou-hidden-source-of-calm-repose": "cw/hymns/1780/193",
    "cw-where-shall-my-wondering-soul-begin": "cw/hymns/1780/29",
}


def load_passages():
    works = defaultdict(list)  # source_id -> [passage dict, ...]
    order = []
    for line in PASSAGES_PATH.open(encoding="utf-8"):
        line = line.strip()
        if not line:
            continue
        p = json.loads(line)
        sid = p["source_id"]
        if sid not in works:
            order.append(sid)
        works[sid].append(p)
    for sid in works:
        works[sid].sort(key=lambda p: p["chunk_index"])
    return works, order


def load_noise():
    noise = {}
    if NOISE_PATH.exists():
        for row in csv.DictReader(NOISE_PATH.open(encoding="utf-8")):
            noise[row["source_id"]] = row
    return noise


def load_sermon_numbering():
    """source_id -> {bicentennial, jackson_running, sugden}, for the 137
    corpus sermons that carry a real Bicentennial number (see
    scripts/build_sermon_numbering.py, Phase 1)."""
    by_source_id = {}
    if SERMON_NUMBERING_PATH.exists():
        for row in csv.DictReader(SERMON_NUMBERING_PATH.open(encoding="utf-8")):
            by_source_id[row["source_id"]] = {
                "bicentennial": int(row["bicentennial"]),
                "jackson_running": int(row["jackson_running"]),
                "sugden": int(row["sugden"]) if row["sugden"] else None,
            }
    return by_source_id


def load_sermon_misattributed():
    """source_id -> real author, for sermons Jackson's edition bundled under
    John Wesley's name but which the Bicentennial editors attribute to
    someone else (see scripts/build_sermon_numbering.py, Phase 1)."""
    by_source_id = {}
    if SERMON_MISATTRIBUTED_PATH.exists():
        for row in csv.DictReader(SERMON_MISATTRIBUTED_PATH.open(encoding="utf-8")):
            if row["real_author"] == "Charles Wesley":
                continue  # already correctly filed as a cw-sermons work
            by_source_id[row["source_id"]] = row["real_author"]
    return by_source_id


def load_journal_works():
    """Group chunked/journal_by_entry.jsonl (Phase 2) by its own "work" field
    (jw/journal/{YYYY}) into work records. Each year is one work with its
    dated entries as ordered passages."""
    if not JOURNAL_ENTRIES_PATH.exists():
        return []
    by_work = defaultdict(list)
    for line in JOURNAL_ENTRIES_PATH.open(encoding="utf-8"):
        line = line.strip()
        if not line:
            continue
        p = json.loads(line)
        by_work[p["work"]].append(p)
    works = []
    for slug in sorted(by_work, key=lambda s: int(s.rsplit("/", 1)[1])):
        passages = sorted(by_work[slug], key=lambda p: p["chunk_index"])
        first = passages[0]
        year = first["year"]
        # Any passage flagged date_precision="range" (Phase 2: unresolved
        # entries silently absorbed into a neighbor) makes the whole year's
        # coverage imprecise in spots — surfaced per-work so a reader isn't
        # told every entry on this page is a single day's writing.
        ranged = [p["anchor"] for p in passages if p.get("date_precision") == "range"]
        works.append({
            "id": slug,
            "corpus": "jw-journal",
            "type": "journal-year",
            "author": "john-wesley",
            "title": f"Journal, {year}",
            "title_alt": [],
            "text_basis": None,
            "date_composed": str(year),
            "date_precision": "year",
            "date_note": (
                f"{len(ranged)} entr{'y' if len(ranged)==1 else 'ies'} this year could not be "
                f"fully dated to a single day and may run past its stated date "
                f"(see content_extends_to on the affected passage): {', '.join(ranged)}"
                if ranged else None
            ),
            "numbering": {"bicentennial": None, "jackson_running": None, "sugden": None},
            "source_edition": {
                "editor": None, "title": None, "edition": None, "place": None,
                "publisher": None, "year": None, "volume": None, "pages": None,
                "scan_url": None, "scan_page_ids": None,
            },
            "transcription": {
                "derived_from": None, "corrected_against_scan": False,
                "corrector": None, "corrected_on": None,
            },
            "modernization": "none",
            "license_text": "Public Domain Mark 1.0",
            "license_apparatus": "CC BY 4.0",
            "wikidata": None,
            "prev": None,
            "next": None,
            "part_of": "jw-journal",
            "editorial_note": None,
            "source_id": f"jw-journal-{year}",
            "passage_ids": [p["id"] for p in passages],
            "word_count": sum(p.get("word_count") or 0 for p in passages),
            "themes_auto": [],
            "open": True,
            "closed_reason": None,
            "legacy_ids": [],
        })
    return works


def load_notes_works():
    """Group chunked/notes_by_chapter.jsonl (Phase 3) — one chapter is one
    work with a single passage."""
    if not NOTES_CHAPTERS_PATH.exists():
        return []
    works = []
    for line in NOTES_CHAPTERS_PATH.open(encoding="utf-8"):
        line = line.strip()
        if not line:
            continue
        p = json.loads(line)
        testament = "New" if p["source_id"] == "jw-notes-nt" else "Old"
        works.append({
            "id": p["work"],
            "corpus": p["source_id"],
            "type": "notes-chapter",
            "author": "john-wesley",
            "title": f"{p['book_name']} {p['chapter']}",
            "title_alt": [],
            "text_basis": f"{p['book_name']} {p['chapter']}",
            "date_composed": str(p["year"]),
            "date_precision": "year",
            "date_note": None,
            "numbering": {"bicentennial": None, "jackson_running": None, "sugden": None},
            "source_edition": {
                "editor": None, "title": None, "edition": None, "place": None,
                "publisher": None, "year": None, "volume": None, "pages": None,
                "scan_url": None, "scan_page_ids": None,
            },
            "transcription": {
                "derived_from": None, "corrected_against_scan": False,
                "corrector": None, "corrected_on": None,
            },
            "modernization": "none",
            "license_text": "Public Domain Mark 1.0",
            "license_apparatus": "CC BY 4.0",
            "wikidata": None,
            "prev": None,
            "next": None,
            "part_of": p["source_id"],
            "editorial_note": None,
            "source_id": p["source_id"],
            "passage_ids": [p["id"]],
            "word_count": p.get("word_count") or 0,
            "themes_auto": [],
            "open": True,
            "closed_reason": None,
            "legacy_ids": [],
        })
    return works


def load_hymns_1780_works():
    """Group chunked/hymns_1780_by_number.jsonl (Phase 4) — one hymn is one
    work with a single passage."""
    if not HYMNS_1780_PATH.exists():
        return []
    works = []
    for line in HYMNS_1780_PATH.open(encoding="utf-8"):
        line = line.strip()
        if not line:
            continue
        p = json.loads(line)
        works.append({
            "id": p["work"],
            "corpus": "cw-hymns-1780",
            "type": "hymn",
            "author": "charles-wesley",
            "title": f"Hymn {p['number']}",
            "title_alt": [f"Hymn {p['ocr_number']}"] if p.get("ocr_number") and p["ocr_number"] != p["number"] else [],
            "text_basis": None,
            "date_composed": "1780",
            "date_precision": "year",
            "date_note": (
                "Numbered by position in the printed collection, not the scanned "
                "number, which OCR misread here — see metadata/hymns-1780-findings.csv."
                if p.get("ocr_number") != p["number"] else None
            ),
            "numbering": {"bicentennial": None, "jackson_running": None, "sugden": None},
            "source_edition": {
                "editor": None, "title": None, "edition": None, "place": None,
                "publisher": None, "year": None, "volume": None, "pages": None,
                "scan_url": p.get("source_url"), "scan_page_ids": None,
            },
            "transcription": {
                "derived_from": None, "corrected_against_scan": False,
                "corrector": None, "corrected_on": None,
            },
            "modernization": "none",
            "license_text": "Public Domain Mark 1.0",
            "license_apparatus": "CC BY 4.0",
            "wikidata": None,
            "prev": None,
            "next": None,
            "part_of": "cw-hymns-1780",
            "editorial_note": None,
            "source_id": "cw-hymns-1780",
            "passage_ids": [p["id"]],
            "word_count": p.get("word_count") or 0,
            "themes_auto": [],
            "open": True,
            "closed_reason": None,
            "legacy_ids": [],
        })
    return works


def strip_prefix(source_id: str, prefixes) -> str:
    for p in prefixes:
        if source_id.startswith(p):
            return source_id[len(p):]
    return source_id


def classify(source_id, passages, sermon_numbering, sermon_misattributed):
    """Return (corpus, slug, kind) for a work. kind is a free-text tag used
    only for the CLAUDE.md-visible summary, not for routing."""
    author = passages[0]["author"]
    types = {p["source_type"] for p in passages}

    if author == "john-wesley":
        if source_id in KNOWN_SERMON_DUPLICATES:
            stub = strip_prefix(source_id, ("jw-sermon-", "jw-"))
            return "jw-sermons-duplicate", f"jw/duplicates/sermon-{stub}", "sermon-duplicate"
        if source_id in sermon_misattributed:
            stub = strip_prefix(source_id, ("jw-sermon-", "jw-"))
            return "jw-sermons-misattributed", f"jw/misattributed/sermon-{stub}", "sermon-misattributed"
        if source_id in sermon_numbering:
            n = sermon_numbering[source_id]["bicentennial"]
            return "jw-sermons", f"jw/sermons/{n:03d}", "sermon"
        if "journal" in types:
            stub = strip_prefix(source_id, ("jw-journal-", "jw-"))
            return "jw-journal-placeholder", f"jw/journal/vol/{stub}", "journal-raw-file"
        if "notes" in types:
            if source_id == "jw-notes-nt":
                return "jw-notes-nt-placeholder", "jw/notes-nt", "notes-whole"
            return "jw-notes-ot-placeholder", "jw/notes-ot", "notes-whole"
        m = LETTER_BULK_RE.match(source_id)
        if m:
            year = m.group(1)
            return "jw-letters-digest", f"jw/letters-digest/{year}", "letter-year-digest"
        m = LETTER_INDIV_RE.match(source_id)
        if m:
            year, seq, recipient = m.groups()
            return "jw-letters", f"jw/letters/{year}/{seq}-{recipient}", "letter"
        # treatise (includes minutes, primitive-physick, etc. — everything left)
        stub = strip_prefix(source_id, ("jw-treatise-", "jw-"))
        return "jw-works", f"jw/works/{stub}", "treatise"

    if author == "charles-wesley":
        m = CW_SERMON_RE.match(source_id)
        if m:
            return "cw-sermons", f"cw/sermons/{m.group(1)}", "sermon"
        if "hymn-collection" in types:
            stub = strip_prefix(source_id, ("cw-duke-", "cw-"))
            return "cw-hymns-collection-placeholder", f"cw/hymns/{stub}", "hymn-collection"
        m = CW_HYMN_INDIV_RE.match(source_id)
        if m:
            num, rest = m.groups()
            return "cw-hymns-misc", f"cw/hymns/misc/{num}-{rest}", "hymn"
        stub = strip_prefix(source_id, ("cw-",))
        return "cw-works", f"cw/works/{stub}", "treatise-or-other"

    raise ValueError(f"unrecognized author {author!r} for source_id {source_id!r}")


def quality_flag(source_id, noise_row, corpus):
    """Return (open: bool, reason: str|None)."""
    if corpus == "jw-letters-digest":
        return False, "abridged-digest-duplicates-individual-letters-same-year"
    if corpus == "jw-sermons-duplicate":
        target = KNOWN_SERMON_DUPLICATES[source_id]
        return False, f"duplicate-of:{target}"
    if source_id in KNOWN_CW_PLACEHOLDERS:
        return False, f"duplicate-of:{KNOWN_CW_PLACEHOLDERS[source_id]}"
    if corpus == "jw-sermons-misattributed":
        return False, "not-composed-by-john-wesley-see-sermon-misattributed.csv"
    if noise_row is None:
        return True, None
    rate = float(noise_row["non_word_rate"] or 0.0)
    if rate > QUALITY_THRESHOLD:
        return False, f"non_word_rate={rate:.3f} exceeds provisional {QUALITY_THRESHOLD:.2f} gate"
    return True, None


def build(check_only: bool):
    passages_by_source, source_order = load_passages()
    noise = load_noise()
    sermon_numbering = load_sermon_numbering()
    sermon_misattributed = load_sermon_misattributed()

    replaced_source_ids = (
        JOURNAL_SOURCE_IDS_REPLACED | NOTES_SOURCE_IDS_REPLACED | {HYMNS_1780_SOURCE_ID_REPLACED}
    )

    works = []
    seen_slugs = {}
    seen_passage_ids = set()
    dupe_slugs = []
    dupe_passages = []
    skipped_old_passages = 0

    for source_id in source_order:
        if source_id in replaced_source_ids:
            # Superseded by the Phase 2-4 re-segmentation loaded below — the
            # whole-source placeholder from cleaned_passages.jsonl is dropped
            # entirely rather than also creating a coarser duplicate work.
            skipped_old_passages += len(passages_by_source[source_id])
            continue
        passages = passages_by_source[source_id]
        corpus, slug, kind = classify(source_id, passages, sermon_numbering, sermon_misattributed)

        if slug in seen_slugs:
            dupe_slugs.append((slug, seen_slugs[slug], source_id))
        seen_slugs[slug] = source_id

        passage_ids = [p["id"] for p in passages]
        for pid in passage_ids:
            if pid in seen_passage_ids:
                dupe_passages.append(pid)
            seen_passage_ids.add(pid)

        first = passages[0]
        noise_row = noise.get(source_id)
        is_open, reason = quality_flag(source_id, noise_row, corpus)

        word_count = sum(p.get("word_count") or 0 for p in passages)
        themes = sorted({t for p in passages for t in p.get("themes", [])})

        work = {
            "id": slug,
            "corpus": corpus,
            "type": kind,
            "author": first["author"],
            "title": first["source_title"],
            "title_alt": [],
            "text_basis": None,
            "date_composed": str(first["year"]) if first.get("year") else None,
            "date_precision": "year" if first.get("year") else "unknown",
            "date_note": None,
            "numbering": sermon_numbering.get(source_id) or {
                "bicentennial": None, "jackson_running": None, "sugden": None,
            },
            "source_edition": {
                "editor": None, "title": None, "edition": None, "place": None,
                "publisher": None, "year": None, "volume": None, "pages": None,
                "scan_url": first.get("source_url"), "scan_page_ids": None,
            },
            "transcription": {
                "derived_from": None,
                "corrected_against_scan": False,
                "corrector": None,
                "corrected_on": None,
            },
            "modernization": "none",
            "license_text": "Public Domain Mark 1.0",
            "license_apparatus": "CC BY 4.0",
            "wikidata": None,
            "prev": None,
            "next": None,
            "part_of": corpus,
            "editorial_note": (
                f"Bundled under John Wesley's name in Jackson's 1872 edition; "
                f"the Bicentennial editors attribute this sermon to "
                f"{sermon_misattributed.get(source_id)}."
                if source_id in sermon_misattributed else None
            ),
            "source_id": source_id,
            "passage_ids": passage_ids,
            "word_count": word_count,
            "themes_auto": themes,
            "open": is_open,
            "closed_reason": reason,
            "legacy_ids": passage_ids,
        }
        works.append(work)

    # Fold in the Phase 2-4 re-segmentation, replacing the placeholder
    # source_ids skipped above.
    segmented_works = load_journal_works() + load_notes_works() + load_hymns_1780_works()
    segmented_passages = 0
    for w in segmented_works:
        if w["id"] in seen_slugs:
            dupe_slugs.append((w["id"], seen_slugs[w["id"]], w["source_id"]))
        seen_slugs[w["id"]] = w["source_id"]
        for pid in w["passage_ids"]:
            if pid in seen_passage_ids:
                dupe_passages.append(pid)
            seen_passage_ids.add(pid)
            segmented_passages += 1
        works.append(w)

    total_passages = (
        sum(len(v) for v in passages_by_source.values())
        - skipped_old_passages
        + segmented_passages
    )
    ok = True
    if dupe_slugs:
        ok = False
        print(f"FAIL: {len(dupe_slugs)} duplicate slug(s):", file=sys.stderr)
        for slug, a, b in dupe_slugs[:20]:
            print(f"  {slug}  <-  {a}  AND  {b}", file=sys.stderr)
    if dupe_passages:
        ok = False
        print(f"FAIL: {len(dupe_passages)} passage(s) assigned to >1 work", file=sys.stderr)
    if len(seen_passage_ids) != total_passages:
        ok = False
        print(
            f"FAIL: {total_passages} passages on disk, {len(seen_passage_ids)} covered by works",
            file=sys.stderr,
        )
    empty = [w["id"] for w in works if not w["passage_ids"]]
    if empty:
        ok = False
        print(f"FAIL: {len(empty)} work(s) with zero passages: {empty[:10]}", file=sys.stderr)

    n_open = sum(1 for w in works if w["open"])
    n_closed = len(works) - n_open
    print(
        f"{len(works)} works from {len(source_order)} sources, "
        f"{total_passages} passages covered. open={n_open} closed={n_closed}"
    )
    by_corpus = defaultdict(int)
    for w in works:
        by_corpus[w["corpus"]] += 1
    for corpus, n in sorted(by_corpus.items()):
        print(f"  {corpus}: {n}")

    if check_only:
        if ok:
            print("CHECK PASSED")
            return 0
        print("CHECK FAILED", file=sys.stderr)
        return 1

    if not ok:
        print("Refusing to write works.jsonl — fix the failures above first.", file=sys.stderr)
        return 1

    with WORKS_OUT.open("w", encoding="utf-8") as f:
        for w in works:
            f.write(json.dumps(w, ensure_ascii=False) + "\n")

    with TITLES_OUT.open("w", encoding="utf-8", newline="") as f:
        writer = csv.writer(f)
        writer.writerow(["source_id", "slug", "title", "corpus", "open"])
        for w in works:
            writer.writerow([w["source_id"], w["id"], w["title"], w["corpus"], w["open"]])

    print(f"Wrote {WORKS_OUT.relative_to(ROOT)} and {TITLES_OUT.relative_to(ROOT)}")
    return 0


def main():
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("--check", action="store_true", help="verify the Phase 0 gate, write nothing")
    args = ap.parse_args()
    sys.exit(build(check_only=args.check))


if __name__ == "__main__":
    main()
