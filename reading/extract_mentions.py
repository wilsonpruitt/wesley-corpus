#!/usr/bin/env python3
"""Stage 1 (free, local): pull every candidate author/book mention from JW journals + letters.
Output: reading/mentions.jsonl  (one row per mention, with sentence + provenance)."""
import json,re,sys,collections,pathlib
ROOT=pathlib.Path(__file__).resolve().parent.parent
ABBR=r'(?:Mr|Mrs|Dr|St|Rev|Mons|Messrs|Bp|Abp|Esq|Col|Capt|Gen|Hon|Mt|Vol|Vols|No|Ch|Chap|Lib|Sect|Ep|Ps|Gr|Lat|Wm|Jno|Thos|Geo|Chas|Jos|Sam|Edw|Hen|Jas)'
def sents(t):
    t=re.sub(r'\s+',' ',t)
    t=re.sub(r'\b(%s)\.'%ABBR,r'\1<DOT>',t)
    t=re.sub(r'\b([A-Z])\.',r'\1<DOT>',t)
    return [s.replace('<DOT>','.').strip() for s in re.split(r'(?<=[.?!])["\')]*\s+(?=[A-Z"“‘\'(])',t) if s.strip()]
TITLE=r'(?:Mr\.|Dr\.|Mrs\.|Bishop|Archbishop|Abp\.|Bp\.|Sir|Lord|Count|Father|Mons\.|Monsieur|Abbé|Professor|Prof\.|St\.|Saint|Rev\.|Messrs\.|Archdeacon|Dean|Cardinal|Pope|Baron|Mr|Dr)'
NAME=r"[A-Z][\w'’\-]+(?:\s+(?:de|du|von|van|of|à|a)\s+[A-Z][\w'’\-]+|\s+[A-Z][\w'’\-]+){0,3}"
titled=re.compile(r'\b(%s)\s+(%s)'%(TITLE,NAME))
quoted=re.compile(r'["“]([A-Z][^"”]{4,110}?)["”]')
WORKS=r'(?:Sermons?|Treatise|Dissertations?|Letters?|Works|Book|Essay|Essays|Notes|History|Life|Tracts?|Hymns|Poems|Account|Answer|Reply|Remarks|Observations|Commentary|Dictionary|Grammar|Analogy|Lexicon|Annals|Meditations|Thoughts|Treatises|Discourses?|Journal|Travels|Antiquities|Philosophy|Divine Legation|Paradise Lost|Institutes)'
poss=re.compile(r"\b(%s)\s+(%s)(?:'s|’s)\s+(?:\w+\s+){0,2}?(%s)"%(TITLE,NAME,WORKS))
READ=re.compile(r'\b(read|reading|perused|looked over|finished|began|studied|translated|abridged|extracted|transcribed|borrowed|bought|recommend\w*|advis\w+ (?:you )?to read|writes|wrote|written|says|saith|observes|asserts|affirms|author|published|printed|quotes?|cites?|according to|tells us|argues|maintains)\b',re.I)
def main():
    out=open(ROOT/'reading/mentions.jsonl','w');n=0
    for l in open(ROOT/'chunked/cleaned_passages.jsonl'):
        d=json.loads(l)
        if d['source_type'] not in('letter','journal'):continue
        for i,s in enumerate(sents(d['text'])):
            rd=bool(READ.search(s));rows=[]
            for m in titled.finditer(s): rows.append(('titled',m.group(0)))
            for m in poss.finditer(s): rows.append(('work-of',m.group(0)))
            for m in quoted.finditer(s): rows.append(('quoted',m.group(1)))
            if rows or rd:
                out.write(json.dumps({'pid':d['id'],'src':d['source_id'],'type':d['source_type'],'year':d.get('year'),'si':i,'read':rd,'cand':rows,'s':s[:600]},ensure_ascii=False)+'\n');n+=1
    print(n,'sentences')
main()
