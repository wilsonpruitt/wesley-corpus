# Editors' bracketed notes served as Wesley's text — audit (2026-12-09)

## The defect
`ocr_cleaning.py` line 49 (`STRIP_SYMBOLS_RE`) deletes `[` and `]` but keeps what was
inside. Every served file goes through `clean_text()`, so editors' notes now read as
Wesley's own sentences on the site, in search, and in the SWI. Example
(`jw-letter-1723-01-to-his-mother-000`, served text):

> I was lately with Mr. Sherman, The Rev. Henry Sherman showed much kindness to the
> brothers. See Journal, i. 56, 62; Diary, if. 98, 99, 120; and letter of Dec. 18, 1724. who…

`scripts/clean_editorial_artifacts.py` (July) removed parenthetical editor citations
and some cross-references. It never handled bracketed notes.

Affected served files: `chunked/cleaned_passages.jsonl` (brackets: 0 left, notes inline),
and the per-entry files built through `clean_text()` (`journal_by_entry.jsonl`, etc.).
The bracketed originals survive in `chunked/passages.jsonl`.

## Census (every bracket in passages.jsonl, no sampling)
`scripts/classify_brackets.py` → `audits/brackets-ledger.tsv`, one row per span.
21,377 spans. John Wesley: 7,109 note/ref, 2,953 journal running heads + 1,437 letter
numbers (drop), ~435 supplied words (keep), a few Wesley-own (keep), 0 unresolved.
Charles Wesley (Duke texts): mostly page markers and headings; 92 attribution notes.

| Family | Editor | Notes found |
|---|---|---|
| Letters | Telford (1931) | ~5,900 spans in 3,008 of 6,742 passages, ~479K chars |
| Journal vol4 parts 09–12 | Curnock (Standard Ed.) | ~1,050 spans in 677 passages, ~223K chars |
| Sermons / treatises | GBGM/Jackson, Sugden, 1862 Minutes | ~220 |

## Rules are not enough
Reading the first-/second-person notes showed that some brackets are WESLEY'S OWN:
- Letters to the Moravians: "[In the answer to this letter, which I received some weeks
  after, this is explained as follows: …]", "[This fact also you grant, and defend thus: …]"
- Journal: whole entries in brackets ("[Sun. 19.-I preached once more in Stokes Croft…]"),
  where Curnock brings in text from another version of the Journal.

So the 2,300 notes settled only by weak rules (length, opening words) or written in
the first or second person are listed in `audits/brackets-risky.tsv` and need a read
in context before anything is moved. The remaining 4,809 carry editor-only markers
(W.H.S., Sermon Register, Crookshank, Tyerman, "vol. iii. p. 23").

## Decided (Wilson, 2026-12-09)
Separate and keep: editors' notes move out of `text` into an `editor_notes` field
labelled with the editor. The site shows them set apart; search, quotation and the
SWI see only Wesley. Supplied words stay in the text.

## Fix method
Cut notes from the SERVED text in place; do not rebuild from passages.jsonl.
Re-cleaning reproduces only 20,446 of 22,218 passages, because the cleaners have
changed since the build, so a rebuild would silently alter ~1,800 passages.

## Separate bug found
Eight CW hymns are served as the bare placeholder "Paste hymn text here" (full + stanza
rows): A Hymn for Christmas Day, And Are We Yet Alive, And Can It Be, Captain of
Israel's Host, Come Let Us Use the Grace Divine, O Thou Who Camest from Above, Thou
Hidden Source of Calm Repose, Where Shall My Wondering Soul Begin.

## Status
- [x] census + rule classification + hand decisions for the residue
- [x] 2,300 risky spans read in context by 6 Sonnet agents (`risky-verdicts-*.tsv`):
      EDITOR 2,210 · WESLEY 58 · SUPPLY 32. Batches 2 and 4 admitted trimmed context;
      their 61 EDITOR rows with first-/second-person wording were re-read by hand: all
      correct (Telford quoting others / translating). 19 cross-batch disagreements on
      duplicate letters: 17 dateline fragments -> SUPPLY by uniform rule, 2 -> WESLEY
      (`risky-overrides.tsv`).
- [x] `separate_editor_notes.py` run on cleaned_passages.jsonl: 6,948 notes + 155 refs
      lifted, 6,326 passages changed, 133,522 words out of the author text (letters 89K,
      journal 38K). 10 spans not located, left in text (`editor-notes-unmatched.tsv`).
- [x] `separate_editor_notes_entries.py` on journal_by_entry.jsonl: 319 notes, 256 entries
      (labelled plain "editor": entries mix Curnock and Jackson sources).
      ⚠ Dockerfile.lite does not COPY journal_by_entry.jsonl, so this file is not deployed.
- [x] web app: numbered markers in the text + "Editor's notes" list (passage + work pages);
      local render checked; sentinels 51 pass, 1 fail (pre-existing: 1739 Preface not ingested).
- [x] Fly deploy 2026-12-09 (92bf8cc), live check OK

## Kept as Wesley's (worth knowing)
Wesley's own bracketed replies in the 1740 Moravian letters; his later footnotes in letters
("(Wesley)", the 1772 notes in the Perronet letter); his sermon footnotes ("Dr. Annesley (my
mother's father)…"); journal entries Curnock bracketed from the 1st edition; Sugden's
bracketed additions in Sermon 53 (Wesley's own text). Flag to verify against print:
`jw-letters-1768-040#2` / `jw-letter-1768-57-…#1` ("'How, then, came the man to break'…"),
NT Notes "[He seems to mean…]".

## Also found
- Some letters are in the corpus TWICE under two id schemes (`jw-letter-1740-05-to-the-church-
  at-herrnhut-001` = `jw-letters-1740-006`). Not investigated.

## Follow-ups done 2026-12-09 (second commit)
- Reading pages were EMPTY in production: Dockerfile.lite never copied journal_by_entry,
  notes_by_chapter, hymns_1780_by_number (web_app skips a missing file silently).
  1,753 pages (56 journal years, 260 NT + 709 OT Notes chapters, 728 1780 hymns). Fixed.
- 8 placeholder hymns -> `duplicate-of:` the copy already in the corpus
  (`KNOWN_CW_PLACEHOLDERS` in build_works.py); work pages 301 there; the stub passages
  are skipped at load. Raw stub files left in place (Wilson's).
- Yearly-digest letters: 2,681 of 2,719 passages duplicate individual letters
  (`scripts/find_digest_duplicates.py` -> `metadata/letters-digest-duplicates.txt`),
  now skipped in search and /random. The other 38 hold text found nowhere else and stay.
- Telford's year introductions (chronology + commentary in 1767, 1770, 1772; chapter
  titles in 1780a, 1786a) lifted out of the digest files' first passages into
  editor_notes (`scripts/lift_telford_year_intros.py`). No other chronology runs found
  in any John Wesley passage.

## Run order after any re-clean of the corpus
`clean_corpus.py` -> `scripts/separate_editor_notes.py` -> `scripts/separate_editor_notes_entries.py`
-> `scripts/lift_telford_year_intros.py` -> `scripts/find_digest_duplicates.py`
