#!/usr/bin/env python3
"""Extract a Jackson sermon body from a ResourceUMC page (HTML on stdin or a file).

Successor to ~/wroot-press/wesley-metaphysical-sermons/build/extract-sermon.py,
which read only <p> blocks. Found 2026-12-10 (wesley-sermons-web step 0): that
silently DROPPED every <ol><li> list. Three real patterns on the site:

  1. A numbered paragraph whose label is its own <p> ("<p><strong>2.</strong></p>")
     followed by <ol> whose <li>s are the paragraph's CONTINUING paragraphs
     (sermon 86). The ol's own 1., 2., 3. are rendering, not Wesley's text:
     the label is merged into the first item, the rest are unnumbered paragraphs.
  2. <li> = one hymn stanza (the item contains <br/> line breaks): kept as a
     verse paragraph, unnumbered (sermons 26, 40).
  3. <li> = a short enumeration in running prose (sermon 138, "three ways"):
     numbered 1., 2., 3. in order. Only used for the sermons in NUMBERED_LISTS;
     every other plain list is treated as pattern 1.

A lone label paragraph ("12.") is merged into the NEXT paragraph (sermon 109).
<h3> headings are dropped, EXCEPT a run of them directly before a verse <ol>,
which is that hymn's title and is kept as one line (sermons 26, 40).
Every <ol> met is reported on stderr as a decision line, so no list choice is silent.

Output format is the same as the old extractor (first paragraph as blockquote
epigraph, one blank line between paragraphs) so unaffected sermons re-extract
byte-identically.

Usage:  extract_resourceumc.py [--jackson N] < page.html > sermon.txt
"""
import sys, re, html, argparse

NUMBERED_LISTS = {138}          # Jackson numbers whose plain <ol> is a real 1-2-3 enumeration
LABEL = re.compile(r'^(?:\d+|[IVXL]+)\.$')
BOILERPLATE = ["Acknowledgements", "Acknowlegements", "Edited by",
               "Wesley Center for Applied", "Christian Classics Ethereal"]


EMPHASIS = False   # --emphasis: keep <em>/<i> as *...* (step 0b, 2026-12-10)


def clean_inner(inner: str) -> str:
    if EMPHASIS:
        inner = re.sub(r"<(em|i)\b[^>]*>", "\x01", inner, flags=re.I)
        inner = re.sub(r"</(em|i)>", "\x02", inner, flags=re.I)
    inner = re.sub(r"<br\s*/?>", "\x00", inner, flags=re.I)
    inner = re.sub(r"<[^>]+>", "", inner)
    inner = html.unescape(inner)
    inner = re.sub(r"\s+", " ", inner)
    inner = re.sub(r"\s*\x00\s*", "\n", inner)
    if EMPHASIS:
        inner = re.sub(r"\x01(\s+)", "\\1\x01", inner)           # keep spaces outside the markers
        inner = re.sub(r"(\s+)\x02", "\x02\\1", inner)
        inner = re.sub(r"\x01\x02|\x02\x01", "", inner)          # empty / adjacent spans
        inner = re.sub(r"\x01([^\x02]*)\x02",                     # close+reopen a span at each line break
                       lambda m: "\x01" + m.group(1).replace("\n", "\x02\n\x01") + "\x02", inner)
        inner = inner.replace("\x01", "*").replace("\x02", "*")
    return inner.strip()


def body_region(raw: str) -> str:
    m = re.search(r"1872 edition", raw, re.I)
    if not m:
        sys.exit("ERROR: '1872 edition' body marker not found")
    end = raw.find("</article>", m.start())
    region = raw[m.start(): end if end != -1 else len(raw)]
    cuts = [i for i in (region.find(k) for k in BOILERPLATE) if i != -1]
    return region[:min(cuts)] if cuts else region


def extract(raw: str, jackson=None):
    region = body_region(raw)
    block_re = re.compile(r"<ol\b[^>]*>(.*?)</ol>|<p\b([^>]*)>(.*?)</p>|<h3\b[^>]*>(.*?)</h3>", re.S | re.I)
    out, notes = [], []
    pending_label = None
    headings = []

    def emit(text, verse=False):
        nonlocal pending_label
        if pending_label:
            text = pending_label + " " + text
            pending_label = None
        out.append(text)

    for m in block_re.finditer(region):
        if m.group(4) is not None:                       # an <h3>
            h = clean_inner(m.group(4))
            if h:
                headings.append(h)
            continue
        if m.group(1) is not None:                       # an <ol>
            items = [clean_inner(x) for x in re.findall(r"<li\b[^>]*>(.*?)</li>", m.group(1), re.S | re.I)]
            raws = re.findall(r"<li\b[^>]*>(.*?)</li>", m.group(1), re.S | re.I)
            items = [(clean_inner(x), bool(re.search(r"<br", x, re.I))) for x in raws]
            items = [(t, v) for t, v in items if t]
            verse = items and all(v for _, v in items)
            if verse:
                kind = "verse-stanzas"
                if headings:
                    emit(" ".join(headings))
                    kind += " +title"
                for t, _ in items:
                    emit(t)
            elif jackson in NUMBERED_LISTS:
                kind = "numbered-enumeration"
                for k, (t, _) in enumerate(items, 1):
                    emit(f"{k}. {t}")
            else:
                kind = "continuing-paragraphs" + ("+label" if pending_label else "")
                for t, _ in items:
                    emit(t)
            headings = []
            notes.append(f"ol: {len(items)} li as {kind}")
            continue
        attrs, inner = m.group(2), m.group(3)
        if "class=" in attrs.lower():
            continue
        text = clean_inner(inner)
        if not text or "text from the 1872 edition" in text.lower():
            continue
        headings = []
        if LABEL.match(text):
            pending_label = text
            notes.append(f"label {text} merged into next block")
            continue
        emit(text)
    if pending_label:
        sys.exit(f"ERROR: label {pending_label} left with nothing after it")
    if not out:
        sys.exit("ERROR: no body paragraphs extracted")
    return out, notes


if __name__ == "__main__":
    ap = argparse.ArgumentParser()
    ap.add_argument("--jackson", type=int)
    ap.add_argument("--emphasis", action="store_true")
    ap.add_argument("file", nargs="?")
    a = ap.parse_args()
    EMPHASIS = a.emphasis
    raw = open(a.file).read() if a.file else sys.stdin.read()
    paras, notes = extract(raw, a.jackson)
    for n in notes:
        print(f"[J{a.jackson}] {n}", file=sys.stderr)
    print("> " + paras[0].replace("\n", "\n> "))
    print()
    for p in paras[1:]:
        print(p)
        print()
