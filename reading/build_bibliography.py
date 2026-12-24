#!/usr/bin/env python3
"""Stage 3 (free): raw_mentions.jsonl -> bibliography.csv, bibliography.md, named-only.csv"""
import json,re,csv,unicodedata,collections,pathlib
ROOT=pathlib.Path(__file__).resolve().parent.parent;R=ROOT/'reading'
def sh(t):
    w=re.findall(r'[a-z]+',t.lower());return [' '.join(w[i:i+8]) for i in range(0,max(1,len(w)-7),4)]
# year lookup for journal passages: vote over shingles of dated journal entries
ent={}
for l in open(ROOT/'chunked/journal_by_entry.jsonl'):
    d=json.loads(l)
    for x in sh(d['text']): ent.setdefault(x,d['year'])
ptext={}
for l in open(ROOT/'chunked/cleaned_passages.jsonl'):
    d=json.loads(l)
    if d['source_type'] in('letter','journal'): ptext[d['id']]=(d['text'],d['source_id'],d['source_type'])
def year(pid):
    t,src,ty=ptext[pid]
    m=re.search(r'-(1[78]\d\d)',src)
    if m and ty=='letter': return int(m.group(1))
    v=collections.Counter(ent[x] for x in sh(t) if x in ent)
    return v.most_common(1)[0][0] if v else None
def fold(s): return ''.join(c for c in unicodedata.normalize('NFKD',s) if not unicodedata.combining(c))
TITLES=r'\b(mr|mrs|dr|rev|st|saint|bishop|bp|archbishop|abp|sir|lord|count|father|mons|monsieur|the|professor|prof|abbe|madame|mad|mademoiselle)\b'
def key(n):
    n=fold(n).lower();n=re.sub(r"[.,'’\"]",' ',n);n=re.sub(TITLES,' ',n);return ' '.join(n.split())
BIBLE=set(map(key,"""Paul the Apostle|Paul|Apostle Paul|David|Moses|Peter|John the Apostle|James the Apostle|Jesus|Jesus Christ|Christ|God|Solomon|Isaiah|Jeremiah|Daniel|Job|Abraham|Isaac|Jacob|Luke|Matthew|Mark|John|Jude|Timothy|Titus|Barnabas|Stephen|Elijah|Ezekiel|Moses|Joshua|the Holy Ghost|Holy Ghost|Holy Writ|the Bible|Bible|Scripture|Scriptures|the Scriptures|the Old Testament|the New Testament|Old Testament|New Testament|Gospel|the Psalmist|Psalmist|Solomon|Joseph|Samuel|Hosea|Amos|Micah|Habakkuk|Malachi|Zechariah|Zephaniah|Nahum|Obadiah|Jonah|Joel|Haggai|Ezra|Nehemiah|the Evangelist|Evangelist|St. John|St. Paul|St. Peter|St. James|St. Luke|St. Matthew|St. Mark|the Apostle""".split('|')))
SELF=set(map(key,['John Wesley','Charles Wesley','Wesley','Mr. Wesley','Mr. John Wesley','Mr. Charles Wesley','Journal','the Journal']))
OWN=set(map(lambda x:re.sub(r'[^a-z0-9]+',' ',x.lower()).strip(),['Primitive Physick','Plain Account','A Plain Account of Christian Perfection','Short Hymns','Hymns','Advice to the Methodists','Second Journal','Third Journal','Thoughts on a Single Life','The Scripture Way of Salvation','Scripture Way of Salvation','Earnest Appeal','Farther Appeal','Character of a Methodist','Large Minutes','Minutes of Conference','Minutes of the Conference','Minutes','Remarks','Sermons','Journal','Notes on the New Testament','Explanatory Notes','Address to the Clergy','Thoughts upon Slavery','Word to a Methodist','The Repentance of Believers','Doctrine of Original Sin','Treatise on Original Sin','Short Hymns on Select Passages of Scripture','Collection of Hymns','Christian Library','Arminian Magazine','Plain Account of the People called Methodists','Compendium of Natural Philosophy','Survey of the Wisdom of God','Journals']))
rows=[json.loads(l) for l in open(R/'raw_mentions.jsonl')];rows=[r for r in rows if 'error' not in r]
print(len(rows),'raw')
sc=collections.Counter()
keep=[]
for r in rows:
    a=(r.get('author') or '').strip();w=(r.get('work_title') or '').strip()
    if not a and not w: sc['no author/work']+=1;continue
    ak=key(a) if a else ''
    if ak in BIBLE and not w: sc['bible figure']+=1;continue
    if w and key(w) in BIBLE: sc['bible work']+=1;continue
    if ak in SELF: sc['wesley self']+=1;continue
    if not a and re.sub(r'[^a-z0-9]+',' ',w.lower()).strip() in OWN: sc['wesley own title']+=1;continue
    r['year']=year(r['pid']);keep.append(r)
print(sc,len(keep),'kept')
# canonicalise authors: surname merge into unique full-name author
STRONG={'read','recommended','published','quoted','cited'}
full=collections.defaultdict(collections.Counter)  # key -> display names
for r in keep:
    a=(r.get('author') or '').strip()
    if a: full[key(a)][a]+=1
bysur=collections.defaultdict(set)
for k,c in full.items():
    t=k.split()
    if len(t)>=2: bysur[t[-1]].add(k)
canon={}
def resolve(a):
    k=key(a);t=k.split()
    if len(t)==1 and k in bysur and len(bysur[k])==1: return next(iter(bysur[k]))
    return k
disp=collections.defaultdict(collections.Counter)
for r in keep:
    a=(r.get('author') or '').strip()
    if not a: r['ck']=None;continue
    ck=resolve(a);r['ck']=ck;disp[ck][a if len(key(a).split())>=2 else a]+=1
def name(ck):
    c=disp[ck];ful=[(n,v) for n,v in c.items() if len(key(n).split())>=2 and not re.match(r'(Mr|Dr|Mrs)\b',n)]
    return max(ful or list(c.items()),key=lambda x:x[1])[0]
def wkey(w):
    w=fold(w).lower();w=re.sub(r'^(the|a|an)\s+','',w);return re.sub(r'[^a-z0-9]+',' ',w).strip()
A=collections.defaultdict(lambda:{'n':0,'kinds':collections.Counter(),'works':collections.defaultdict(lambda:{'t':collections.Counter(),'kinds':collections.Counter(),'ev':[],'pids':[],'yrs':[]}),'yrs':[],'noworks':[]})
for r in keep:
    ck=r['ck'] or ('~'+wkey(r['work_title']));a=A[ck];a['n']+=1;a['kinds'][r['kind']]+=1
    if r['year']:a['yrs'].append(r['year'])
    if r.get('work_title'):
        wk=wkey(r['work_title']);w=a['works'][wk];w['t'][r['work_title']]+=1;w['kinds'][r['kind']]+=1;w['ev'].append(r['evidence']);w['pids'].append(r['pid']);
        if r['year']:w['yrs'].append(r['year'])
    else: a['noworks'].append((r['kind'],r['evidence'],r['pid'],r['year']))
def tier(a,ck):
    return 'A' if (set(a['kinds'])&STRONG or a['n']>=3) else 'B'
LINK='https://corpus.historyofmethodism.com/passage/'
def yr(l): return (min(l),max(l)) if l else ('','')
out=[];md=['# John Wesley\'s reading, from his Journal and Letters\n','Auto-extracted (Haiku, full pass over every journal and letter passage) and merged. Kinds: **read** = Wesley says he read/studied it; **rec** = recommended; **pub** = abridged/translated/printed; **quo** = quoted; **cit** = cited as authority/opponent; **men** = named in passing. Passage links go to corpus.historyofmethodism.com.\n']
cnt=collections.Counter()
for ck,a in sorted(A.items(),key=lambda kv:(-sum(kv[1]['kinds'][k]*{'read':5,'recommended':4,'published':4,'quoted':2,'cited':2,'mentioned':1}[k] for k in kv[1]['kinds']),kv[0])):
    t=tier(a,ck);cnt[t]+=1
    nm=name(ck) if not ck.startswith('~') else '[Unattributed] '
    lo,hi=yr(a['yrs'])
    out.append({'tier':t,'author':nm if not ck.startswith('~') else '','work':'','mentions':a['n'],'read':a['kinds']['read'],'recommended':a['kinds']['recommended'],'published':a['kinds']['published'],'quoted':a['kinds']['quoted'],'cited':a['kinds']['cited'],'mentioned':a['kinds']['mentioned'],'first_year':lo,'last_year':hi,'example':'', 'passages':''})
    if t!='A':
        for wk,w in a['works'].items():
            lo,hi=yr(w['yrs']);out.append({'tier':t,'author':nm if not ck.startswith('~') else '','work':w['t'].most_common(1)[0][0],'mentions':sum(w['kinds'].values()),'read':w['kinds']['read'],'recommended':w['kinds']['recommended'],'published':w['kinds']['published'],'quoted':w['kinds']['quoted'],'cited':w['kinds']['cited'],'mentioned':w['kinds']['mentioned'],'first_year':lo,'last_year':hi,'example':w['ev'][0][:200],'passages':' '.join(LINK+p for p in w['pids'][:3])})
        continue
    lo,hi=yr(a['yrs']);ks=' · '.join(f"{k[:3] if k!='recommended' else 'rec'} {v}" for k,v in a['kinds'].most_common())
    md.append(f"\n## {nm}\n*{a['n']} mention{'s' if a['n']>1 else ''}"+(f", {lo}–{hi}" if lo else '')+f"* — {ks}\n")
    for wk,w in sorted(a['works'].items(),key=lambda kv:-sum(kv[1]['kinds'].values())):
        lo,hi=yr(w['yrs']);ks=', '.join(f"{k} {v}" for k,v in w['kinds'].most_common())
        pid=w['pids'][0];md.append(f"- *{w['t'].most_common(1)[0][0]}* ({ks}{', '+str(lo)+('–'+str(hi) if hi!=lo else '') if lo else ''}) — “{w['ev'][0][:160]}” [↗]({LINK}{pid})")
        out.append({'tier':'A','author':nm if not ck.startswith('~') else '','work':w['t'].most_common(1)[0][0],'mentions':sum(w['kinds'].values()),'read':w['kinds']['read'],'recommended':w['kinds']['recommended'],'published':w['kinds']['published'],'quoted':w['kinds']['quoted'],'cited':w['kinds']['cited'],'mentioned':w['kinds']['mentioned'],'first_year':lo,'last_year':hi,'example':w['ev'][0][:200],'passages':' '.join(LINK+p for p in w['pids'][:3])})
    nw=a['noworks']
    if nw:
        best=sorted(nw,key=lambda x:{'read':0,'recommended':1,'published':2,'quoted':3,'cited':4,'mentioned':5}[x[0]])[:2]
        for k,e,p,y in best: md.append(f"- *(no title)* {k}{' '+str(y) if y else ''} — “{e[:160]}” [↗]({LINK}{p})")
(R/'bibliography.md').write_text('\n'.join(md)+'\n')
cols=list(out[0].keys())
w=csv.DictWriter(open(R/'bibliography.csv','w',newline=''),fieldnames=cols);w.writeheader();w.writerows(out)
print(cnt,len(out),'csv rows')
