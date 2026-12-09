# Not Wesley: quarantined files

Files here were once filed under John Wesley in this corpus but are by someone else.
Nothing in the pipeline reads this folder. Keep them out of `cleaned/` and `raw/`.

| File | Real author/source | History |
|---|---|---|
| `barnes-notes-on-nt-ephesians-to-philemon.txt` | Albert Barnes, *Notes on the New Testament* (ed. Robert Frew; Baker Books reprint of the 1847 Blackie text), Ephesians–Philemon volume. "Wesley" appears 0 times. | Sat at `cleaned/john-wesley/notes-on-new-testament.txt`. It was chunked as `jw-notes-nt` until 2026-05-13, when it was re-ingested from the genuine CCEL text. Moved here 2026-12-09 because full-text scoring and cura-animarum sweeps kept treating it as Wesley. |

## Where Wesley's NT Notes actually are
- `raw/john-wesley/notes-on-new-testament-wesley.txt`: CCEL *Explanatory Notes upon the NT*, NT only. Source for `jw-notes-nt` (`scripts/segment_notes.py`).
- `cleaned/john-wesley/notes-on-new-testament-wesley.txt`: cleaned copy of the same text.
- `raw/john-wesley/wesley-notes-nt-ccel.txt`: despite the name, the WHOLE CCEL *Notes on the Bible* (NT, then OT from "NOTES ON THE FIRST BOOK OF MOSES"). Not read by this repo's pipeline.
