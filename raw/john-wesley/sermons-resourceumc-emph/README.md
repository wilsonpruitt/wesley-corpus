# Sermons with Wesley's italics (`*…*`)

Same text as `../sermon-*.txt` plus emphasis markers, from `scripts/extract_resourceumc.py --emphasis`.
Kept apart so corpus search/chunking never sees `*`. Used by the sermons site (`~/wesley-sermons-web`).

Gate for every file here: with `*` removed it must equal `../<same filename>` byte-for-byte.
Source pages: ResourceUMC via the Wayback Machine, fetched with a browser (Playwright) on Wilson's
instruction, 2026-12-10. Filled one sermon at a time as each is translated (b001 first).
