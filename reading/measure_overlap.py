import json,re,collections
P=[json.loads(l) for l in open('chunked/cleaned_passages.jsonl')]
W=lambda t:re.findall(r'[a-z]+',t.lower())
def full(t):
    w=W(t);return {' '.join(w[i:i+6]) for i in range(max(1,len(w)-5))}
g=collections.defaultdict(list)
for d in P:
    if d['source_type']=='letter': g['yearly' if re.match(r'jw-letters-',d['source_id']) else 'indiv'].append(d)
    elif d['source_type']=='journal': g['jcurnock' if 'vol4-part' in d['source_id'] else 'jjackson'].append(d)
S={k:set().union(*(full(d['text']) for d in v)) for k,v in g.items()}
for a,b in(('yearly','indiv'),('indiv','yearly'),('jcurnock','jjackson')):
    cov=[(len((f:=full(d['text']))&S[b])/len(f),d) for d in g[a]]
    n=sum(d['word_count'] for _,d in cov)
    print(a,'in',b,'| words',n,'| passages covered>=.5:',sum(c>=.5 for c,_ in cov),'of',len(cov),'| uncovered(<.2):',sum(c<.2 for c,_ in cov))
    by=collections.Counter(d['source_id'] for c,d in cov if c<.2);print('   uncovered by source',by.most_common(8))
