#!/usr/bin/env python3
"""Stage 2b (free): tie each raw mention to ONE canonical place (a dated Journal entry or an
individual letter), so text the corpus holds twice is counted once. -> reading/mentions_canonical.jsonl"""
import json,re,collections,pathlib,unicodedata
ROOT=pathlib.Path(__file__).resolve().parent.parent;R=ROOT/'reading'
def W(t):
    t=''.join(c for c in unicodedata.normalize('NFKD',t) if not unicodedata.combining(c)); return re.findall(r'[a-z]+',t.lower())
def grams(w,n): return {' '.join(w[i:i+n]) for i in range(max(0,len(w)-n+1))}
C={};idx3=collections.defaultdict(set);idx6=collections.defaultdict(set)
def add(cid,meta,text):
    w=W(text);C[cid]=meta
    for g in grams(w,3): idx3[g].add(cid)
    for g in grams(w,6): idx6[g].add(cid)
for l in open(ROOT/'chunked/journal_by_entry.jsonl'):
    d=json.loads(l);add(d['id'],{'type':'journal','date':d['date'],'year':d['year'],'url':f"/{d['work']}#{d['anchor']}",'title':d['source_title']},d['text'])
P={};letters=collections.defaultdict(list)
for l in open(ROOT/'chunked/cleaned_passages.jsonl'):
    d=json.loads(l)
    if d['source_type'] not in('letter','journal'):continue
    P[d['id']]=d
    if d['source_type']=='letter' and not d['source_id'].startswith('jw-letters-'): letters[d['source_id']].append(d)
for sid,ps in letters.items():
    m=re.search(r'-(1[78]\d\d)',sid);ps.sort(key=lambda d:d['chunk_index'])
    add(sid,{'type':'letter','date':None,'year':int(m.group(1)) if m else None,'url':'/passage/'+ps[0]['id'],'title':ps[0]['source_title']},' '.join(p['text'] for p in ps))
cache={}
def passage_cands(pid):
    if pid not in cache:
        c=collections.Counter()
        for g in grams(W(P[pid]['text']),6):
            s=idx6.get(g,())
            if len(s)<=5:
                for x in s:c[x]+=1
        cache[pid]={x:n for x,n in c.items() if n>=4}
    return cache[pid]
out=[];stat=collections.Counter()
for l in open(R/'raw_mentions.jsonl'):
    r=json.loads(l);cand=passage_cands(r['pid']);want=P[r['pid']]['source_type']
    ev=grams(W(r['evidence']),3)|grams(W(r['as_written']),3);sc=collections.Counter()
    for g in ev:
        for x in idx3.get(g,()):
            if x in cand: sc[x]+=1
    if sc and sc.most_common(1)[0][1]>=max(1,.25*len(ev)): cid=max(sc,key=lambda x:(sc[x],cand[x]));stat['evidence']+=1
    elif cand: cid=max(cand,key=cand.get);stat['passage only']+=1
    else: cid=None;stat['unmapped '+want]+=1
    r['cid']=cid;r.update({'c_'+k:v for k,v in (C[cid] if cid else {}).items()});out.append(r)
with open(R/'mentions_canonical.jsonl','w') as f:
    for r in out:f.write(json.dumps(r,ensure_ascii=False)+'\n')
print(len(out),stat)
fold=lambda s:' '.join(W(s or ''))
sur=lambda a:(W(re.sub(r'\(.*?\)','',a)) or [''])[-1]
place=collections.Counter()
A=collections.defaultdict(lambda:collections.defaultdict(set))
for r in out:
    a=r.get('author')
    if not a or 'wesley' in a.lower(): continue
    A[sur(a)][r['kind']].add(r['cid'] or r['pid'])
uniq=lambda k:len(set().union(*A[k].values()))
print('distinct surnames',len(A));
for k in sorted(A,key=lambda k:-len(A[k].get('read',())))[:25]: print(k,'read',len(A[k]['read']),'places',uniq(k))
