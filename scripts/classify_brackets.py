"""Classify every square-bracketed span in chunked/passages.jsonl.

The OCR cleaner (ocr_cleaning.STRIP_SYMBOLS_RE) deletes '[' and ']' but keeps
what was inside, so editors' notes (Telford, Curnock, Jackson/GBGM, Duke)
end up reading as Wesley's own words in cleaned_passages.jsonl. This script
decides, span by span, what each bracket is. Output:
audits/brackets-ledger.tsv, one row per span.

Classes
  note        editor's note -> move out of the text into editor_notes
  ref         editor-added scripture reference -> editor_notes
  drop        apparatus with no reading value (letter numbers, running heads,
              page markers, 'John Wesley Signature')
  supply      editor-supplied word(s) restoring the text -> keep the words
  keep        bracket is part of the author's text, or a heading -> keep
  residue     no rule fires -> needs a human/agent read
"""
import csv, json, re, sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
BR = re.compile(r'\[([^\[\]]{1,3000})\]')

CITE = re.compile(r"\b(vol|vols|pp?|ch|chap|No|ed|edn|ff)\.|W\.\s?H\.\s?S|\bWorks\b|\bJournal\b|\bDiary\b|"
                  r"\bletters? (of|to)\b|\bProceedings\b|\bLife of\b|\bMagazine\b|\bMag\.|\bLetters\b|"
                  r"\bSermon Register\b|\bTyerman\b|\bCurnock\b|\bTelford\b|\bMoore\b|\bWhitehead\b|"
                  r"\bCrookshank\b|\bJackson\b|\bSee (above|below|next|previous|letter|Journal|Works)|-EDIT\.|\bEd\.",
                  re.I)
GLOSS_START = re.compile(r"^(See|Cf\b|cf\b|Vide|Probably|Possibly|Apparently|Evidently|Perhaps|i\.\s?e\.|Referring|"
                         r"Written|Note|This |These |That is|Afterwards|Later|Now |Then |Not |Mr\.|Mrs\.|Miss |Rev\.|"
                         r"Dr\.|Sir |Lady |Lord |Captain|Brother of|Sister of|Wife of|Son of|Daughter of|Of the |"
                         r"At |In the |On the |He |She |They |It was|His |Her |The |New Style|Old Style|Postmark|"
                         r"Endorsed|Address|Addressed|Original|MS\.|Copy|Draft|Orig\.|Wesley|John Wesley|Charles Wesley|"
                         r"Samuel Wesley|Mrs\. Wesley|Euseby|Above|Below)")
SCRIPTURE = re.compile(r"^(cf\.\s*)?(See\s+)?([1-3I]{1,3}\.?\s?)?(Gen|Exod|Ex|Lev|Num|Deut|Josh|Judg|Ruth|Sam|Kgs|Kings|Chron|Ezra|Neh|"
                       r"Esth|Job|Ps|Psa|Psalm|Prov|Eccl|Eccles|Song|Isa|Jer|Lam|Ezek|Dan|Hos|Joel|Amos|Obad|Jonah|"
                       r"Mic|Nah|Hab|Zeph|Hag|Zech|Mal|Matt|Mark|Luke|John|Acts|Rom|Cor|Gal|Eph|Phil|Col|Thess|Tim|"
                       r"Titus|Philem|Heb|Jas|James|Pet|Jude|Rev)[a-z]*\.?\s*\d+[:.,]\s*\d+[\d\s:;,.\-–]*$")
DATEISH = re.compile(r"^(c\.\s*)?(Jan|Feb|Mar|Apr|May|June?|July?|Aug|Sept?|Oct|Nov|Dec)[a-z]*\.?\s+\d{1,2},?\s+\d{4}\.?$|^\d{4}\.?$|^(c\.\s*)?\d{4}[-–]\d{2,4}\.?$")


LIT = re.compile(r"Paradise Lost|Paradise Regained|Horace|Virgil|Juvenal|Ovid|Persius|Terence|Cicero|Seneca|Homer|Hamlet|Shakespeare|"
                 r"\bIbid\b|Imitation|Confessions|Augustine|Wisdom of Solomon|Ecclus|Prior's|Herbert|Milton|Pope's|Young's|"
                 r"Night Thoughts|Spectator|Tatler|Kempis|Hudibras|Dryden|Cowley|Epistle to|Odes|Satires|Aeneid|Georgics|Wesley's Veterans")
ROMAN_SCRIPT = re.compile(r"^([1-3]\s)?(Gen|Exod|Lev|Num|Deut|Josh|Judg|Sam|Kings|Chron|Neh|Job|Ps|Psalm|Prov|Eccles|Isa|Jer|Lam|Ezek|Dan|Hos|"
                          r"Matt|Mark|Luke|John|Acts|Rom|Cor|Gal|Eph|Phil|Col|Thess|Tim|Titus|Heb|James|Pet|Jude|Rev)[a-z]*\.?\s+[ivxlc]+\.\s*\d")
CONDITION = re.compile(r"illegible|torn|blank|Fragment|Translation|Pieces|erased|obliterated|cut off|missing|damaged|"
                       r"On leaf|endorsement|In another letter|And again in|Compare\b|Errington's note|None\.", re.I)
DATELINE = re.compile(r"^([A-Z][A-Z\-' ]{2,}|London|Bristol|Dublin|Edinburgh|Leeds|Oxford|Newcastle|Cork)\b[ ,.]*"
                      r"((Jan|Feb|Mar|Apr|May|June?|July?|Aug|Sept?|Oct|Nov|Dec)[a-z]*\.?\s*\d{0,2},?\s*(\d{4})?\.?)?$"
                      r"|^(About |End of |Early |Late |Middle of )?(Jan|Feb|Mar|Apr|May|June?|July?|Aug|Sept?|Oct|Nov|Dec)[a-z]*\.?(\s+\d{1,2}(\s+and\s+\d{1,2})?)?,?\s*(\d{4})?\.?$")


# Hand decisions for the spans no rule settled (read in context 2026-12-09).
# key = span text stripped; value = (class, reason)
HAND = {
    # letters / journal: Telford's and Curnock's identifications
    **{k: ("note", "editor's identification") for k in [
        "Peard Dickinson.", "Gouda.", "Cologne.", "Ronneburg.", "Calne.", "West Street.", "Michael Fenwick.",
        "Dickens.", "Bridlington.", "Damaris Perronet.", "Samuel Malenoir.", "For America.", "In 1775.",
        "St. Edmunds", "Thomas Broster.", "Thomas Mitchell.", "St. George's.", "Anton Seifart.", "In Bristol.",
        "In Grimsby.", "St. Thomas's.", "Matlock Bath.", "Fri. 17"]},
    # journal: editor's English renderings of Wesley's Latin
    **{k: ("note", "editor's translation of Wesley's Latin") for k in [
        "Happy pair!", "from what is alleged and proved,", "most heartily desired by me !", "Sacred Meditations ;",
        "Sacred Philosophy ;", "the pomp of the man!", "Sacred Philosophy.", "How was I disappointed !", "the work of God"]},
    "About thirteen and three quarter cents, American.": ("note", "American editor's money gloss"),
    # sermons: editor names the source, the date, or the subject
    **{k: ("note", "editor's source identification") for k in [
        "Article 17", "Office of consecrating Priests", "Visitation of the Sick", "Collect before Holy Communion",
        "Order of Confirmation", "De Mortalitate", "Viz., Redeeming time from Sleep",
        "alma mater: The University of Oxford", "probably Wesley's last sermon",
        "Preached at Bristol, March 5, 1784", "Tunbridge Wells, Dec. 6, 1784"]},
    **{k: ("ref", "editor-added scripture reference") for k in [
        "Wisdom 1:12", "Ps. 68:18; cf. Eph. 4:8", "Jas. 2", "John 1", "Jer. 35", "Matt. 23"]},
    # supplied words: keep in the text
    **{k: ("supply", "editor-supplied word(s), read in context") for k in [
        "Carn Brea", "Newton", "William", "Fenelon", "Alexander", "Thomas", "to the Word of God", "Verily", "And",
        "because they cannot help it, only", "Complete", "But what is courtesy?", "trade"]},
    "He seems to mean, that righteousness, peace, and joy, which constitute the present inward kingdom of heaven.":
        ("keep", "Wesley's interjection inside a quotation (verify vs 1755 ed.)"),
}

def editor_for(p):
    st, sid = p["source_type"], p["source_id"]
    if p["author"] == "charles-wesley":
        return "Duke Center for Studies in the Wesleyan Tradition (ed.)"
    if st == "letter":
        return "John Telford (ed., 1931)"
    if st == "journal":
        return "Nehemiah Curnock (ed., Standard Edition)"
    if sid.startswith("jw-minutes"):
        return "Minutes, 1862 edition (ed.)"
    if st == "sermon":
        return "sermon edition (ed.)"
    return "editor"


def classify(p, s):
    t = s.strip()
    w = len(t.split())
    sid, st = p["source_id"], p["source_type"]

    # --- Charles Wesley (Duke texts) ---
    if p["author"] == "charles-wesley":
        if re.fullmatch(r"Page(\s+\d+)?", t): return "drop", "page marker"
        if re.fullmatch(r"\d+", t): return "keep", "stanza/hymn number"
        if "Paste hymn text here" in t: return "residue", "PLACEHOLDER: hymn text missing"
        if re.search(r"Baker list|Charles Wesley\s*\(\?\)|incorporating|giving only|^CW$|attribut", t, re.I):
            return "note", "Duke attribution note"
        return "keep", "heading / title / running head"

    # --- John Wesley ---
    key = " ".join(t.split())
    if key in HAND: return HAND[key]
    if key.startswith("Chester-le-Street. It is unfortunate"): return "note", "editor's identification"
    if key.startswith("Predestination, con fusion"): return "keep", "bracket in the 18th-c. print (OCR)"
    if st == "notes":
        if re.fullmatch(r"\d+\.", t): return "keep", "Wesley's own numbering"
        return "residue", "bracket inside Explanatory Notes"
    if sid == "jw-sermon-053":
        if t.startswith("Sugden's edition"): return "note", "editor's statement"
        if t.startswith("This was his own wish"): return "note", "editor's note"
        return "keep", "Wesley's own addition (Sugden brackets)"
    if re.fullmatch(r"\d+", t): return "drop", "editor's letter/item number"
    if re.fullmatch(r"Journal,?\s*\d{4}", t): return "drop", "running head"
    if t == "John Wesley Signature": return "drop", "signature placeholder"
    if re.fullmatch(r"[ivxlc]+", t.strip(" ."), re.I) and st == "treatise": return "drop", "page number"
    if re.fullmatch(r"Preface|Illustration|Price .*", t, re.I): return "keep", "title-page / heading"
    if SCRIPTURE.match(t): return "ref", "editor-added scripture reference"
    if CITE.search(t): return "note", "citation marker"
    if GLOSS_START.match(t) and w >= 2: return "note", "gloss opening"
    if DATEISH.match(t): return "note", "editor's date"
    if w >= 7: return "note", "long (7+ words)"
    # --- second-round rules (residue review 2026-12-09) ---
    if re.match(r"^\s*['‘“\"]", t): return "note", "translation / quoted gloss"
    if LIT.search(t): return "note", "literary or patristic reference"
    if ROMAN_SCRIPT.match(t): return "ref", "editor-added scripture reference (roman chapter)"
    if CONDITION.search(t): return "note", "editor on the manuscript's condition"
    if DATELINE.match(t): return "note", "editor-supplied dateline"
    if w >= 3 and re.match(r"[A-Z]", t) and t.rstrip().endswith((".", ":")): return "note", "editor's explanatory sentence"
    if st == "letter" and (w <= 6) and not t.rstrip().endswith("."): return "supply", "restored words (torn/omitted text)"
    if w <= 3 and (t[:1].islower() or not re.search(r"[A-Z]", t[:1])):
        return "supply", "short lower-case supply"
    if w == 1 and st == "journal": return "supply", "single word (name/place restoration)"
    return "residue", "no rule fired"


def main():
    out = ROOT / "audits" / "brackets-ledger.tsv"
    rows = []
    with open(ROOT / "chunked" / "passages.jsonl") as f:
        for line in f:
            p = json.loads(line)
            for i, m in enumerate(BR.finditer(p["text"])):
                cls, why = classify(p, m.group(1))
                rows.append([p["id"], i, p["author"], p["source_type"], cls, why,
                             editor_for(p) if cls in ("note", "ref") else "",
                             m.group(1).replace("\t", " ").replace("\n", " ")])
    with open(out, "w", newline="") as f:
        wr = csv.writer(f, delimiter="\t")
        wr.writerow(["passage_id", "span_index", "author", "source_type", "class", "rule", "editor", "span"])
        wr.writerows(rows)
    from collections import Counter
    c = Counter((r[2][:2], r[3], r[4]) for r in rows)
    for k in sorted(c): print(*k, c[k], sep="\t")
    print("total", len(rows), "->", out)


if __name__ == "__main__":
    main()
