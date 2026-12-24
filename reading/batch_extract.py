#!/usr/bin/env python3
"""Stage 2: Haiku reads every unique journal/letter passage and lists authors/works Wesley names.
usage: uv run --with anthropic reading/batch_extract.py {prep|pilot|submit|status|collect}
Key: Keychain service anthropic-api (never ANTHROPIC_API_KEY)."""
import json,re,sys,subprocess,pathlib,time
import anthropic
ROOT=pathlib.Path(__file__).resolve().parent.parent;R=ROOT/'reading'
MODEL='claude-haiku-5-5'
KEY=subprocess.check_output(['security','find-generic-password','-s','anthropic-api','-w']).decode().strip()
cl=anthropic.Anthropic(api_key=KEY)
SYSTEM="""You are building a bibliography of John Wesley's own reading and study from his Journal and letters (18th century English).
Given several numbered passages (PASSAGE 1, 2, ...), call record_mentions with EVERY author, book, or periodical Wesley names, alludes to by title, or attributes a statement to.
Rules:
- Include: authors (ancient, patristic, medieval, continental, English), titled works, periodicals/newspapers, and authors named only by surname ("Mr. Law", "Bengelius", "Kempis"). Resolve a surname to the full person ONLY if the passage or well-known 18th-c. usage makes it certain; otherwise give the name as written and set certain=false.
- Exclude: the Bible and its books, Wesley's own works and Charles Wesley's hymns, the Book of Common Prayer/Homilies/Articles are INCLUDED only if named as a text read or cited as authority (kind=cited). Exclude people mentioned only as acquaintances, correspondents, preachers or subjects of visits, unless a written work of theirs is named or they are called an author/writer.
- kind: read (Wesley says he read/perused/studied/finished it), recommended (he tells someone to read it), published (he abridged, translated, extracted, printed or edited it), quoted (he quotes or paraphrases it), cited (he names it as authority or opponent), mentioned (named only in passing, e.g. an author whose view he describes).
- evidence: a short verbatim excerpt (<=200 chars) from the passage showing the mention. Never invent text.
- work_title: as Wesley gives it, else null. author: best-known full name if certain, else as written.
- passage: the number of the passage the mention appears in.
- If nothing qualifies, return an empty list. Be exhaustive; do not skip minor mentions."""
TOOL={"name":"record_mentions","description":"Record authors/works named in the passage","input_schema":{"type":"object","properties":{"mentions":{"type":"array","items":{"type":"object","properties":{
 "as_written":{"type":"string"},"author":{"type":["string","null"]},"work_title":{"type":["string","null"]},
 "kind":{"type":"string","enum":["read","recommended","published","quoted","cited","mentioned"]},
 "passage":{"type":"integer"},"certain":{"type":"boolean"},"evidence":{"type":"string"}},"required":["passage","as_written","author","work_title","kind","certain","evidence"]}}},"required":["mentions"]}}
def shingles(t):
    w=re.findall(r'[a-z]+',t.lower());return {' '.join(w[i:i+8]) for i in range(0,max(1,len(w)-7),4)}
def prep():
    idx=set();units=[];skipped=0
    for l in open(ROOT/'chunked/cleaned_passages.jsonl'):
        d=json.loads(l)
        if d['source_type'] not in('letter','journal'):continue
        s=shingles(d['text']);frac=sum(1 for x in s if x in idx)/max(1,len(s));idx|=s
        if frac>0.6: skipped+=1;continue
        units.append({'cid':'p%05d'%len(units),'pid':d['id'],'src':d['source_id'],'title':d['source_title'],'type':d['source_type'],'year':d.get('year'),'text':d['text']})
    with open(R/'units.jsonl','w') as f:
        for u in units:f.write(json.dumps(u,ensure_ascii=False)+'\n')
    print(len(units),'units;',skipped,'duplicates skipped;',sum(len(u['text'].split()) for u in units),'words')
def groups(maxw=1800):
    gs=[];cur=[]
    for u in units():
        w=sum(len(x['text'].split()) for x in cur)
        if cur and (w+len(u['text'].split())>maxw or u['src']!=cur[0]['src'] or len(cur)>=6):gs.append(cur);cur=[]
        cur.append(u)
    if cur:gs.append(cur)
    return gs
def req(g,n):
    msg='\n\n'.join(f"PASSAGE {i+1} -- {u['title']} ({u['type']})\n{u['text']}" for i,u in enumerate(g))
    return {"custom_id":'g%05d'%n,"params":{"model":MODEL,"max_tokens":8192,"system":SYSTEM,"tools":[TOOL],"tool_choice":{"type":"tool","name":"record_mentions"},"messages":[{"role":"user","content":msg}]}}
def req_old(u):
    msg=f"Source: {u['title']} ({u['type']}{', '+str(u['year']) if u['year'] else ''})\n\nPASSAGE:\n{u['text']}"
    return {"custom_id":u['cid'],"params":{"model":MODEL,"max_tokens":4096,"system":SYSTEM,"tools":[TOOL],"tool_choice":{"type":"tool","name":"record_mentions"},"messages":[{"role":"user","content":msg}]}}
def units():return [json.loads(l) for l in open(R/'units.jsonl')]
def pilot():
    import random;random.seed(7);gs=groups();tin=tout=0;print(len(gs),'requests')
    for g in random.sample(gs,3):
        m=cl.messages.create(**req(g,0)['params']);tin+=m.usage.input_tokens;tout+=m.usage.output_tokens
        print('\n## group of',len(g),g[0]['title'],sum(len(u['text'].split()) for u in g),'w')
        for x in m.content[0].input['mentions']:print('  ',x['passage'],x['kind'],'|',x['author'],'|',x['work_title'],'|',x['certain'],'|',x['evidence'][:80])
    print('\ntokens in/out',tin,tout)
def submit():
    gs=groups();b=cl.messages.batches.create(requests=[req(g,i) for i,g in enumerate(gs)])
    (R/'batch_id.txt').write_text(b.id);print(b.id,b.processing_status,len(gs))
def status():
    b=cl.messages.batches.retrieve((R/'batch_id.txt').read_text().strip());print(b.processing_status,b.request_counts)
def collect():
    bid=(R/'batch_id.txt').read_text().strip();gs=groups();n=err=0
    with open(R/'raw_mentions.jsonl','w') as f:
        for r in cl.messages.batches.results(bid):
            g=gs[int(r.custom_id[1:])]
            if r.result.type!='succeeded':err+=1;f.write(json.dumps({'cid':r.custom_id,'error':r.result.type,'pids':[u['pid'] for u in g]})+'\n');continue
            ms=next(c.input['mentions'] for c in r.result.message.content if c.type=='tool_use')
            if isinstance(ms,str):
                try: ms=json.loads(ms)
                except Exception: err+=1;f.write(json.dumps({'cid':r.custom_id,'error':'bad-string','pids':[u['pid'] for u in g]})+'\n');continue
            for m in ms:
                if not isinstance(m,dict):continue
                i=m.get('passage',1)-1;u=g[i] if 0<=i<len(g) else g[0]
                m.update(pid=u['pid'],src=u['src'],type=u['type'],year=u['year']);f.write(json.dumps(m,ensure_ascii=False)+'\n');n+=1
    print(n,'mentions;',err,'failed requests')
def retry():
    gs=groups();bad=[json.loads(l) for l in open(R/'raw_mentions.jsonl')];bad=[b for b in bad if 'error' in b];n=0
    keep=[l for l in open(R/'raw_mentions.jsonl') if 'error' not in json.loads(l)]
    with open(R/'raw_mentions.jsonl','w') as f:
        f.writelines(keep)
        for b in bad:
            g=gs[int(b['cid'][1:])]
            for attempt in range(3):
                m=cl.messages.create(**req(g,0)['params']);ms=m.content[0].input['mentions']
                if isinstance(ms,str):
                    try: ms=json.loads(ms)
                    except Exception: continue
                for x in ms:
                    if not isinstance(x,dict):continue
                    i=x.get('passage',1)-1;u=g[i] if 0<=i<len(g) else g[0]
                    x.update(pid=u['pid'],src=u['src'],type=u['type'],year=u['year']);f.write(json.dumps(x,ensure_ascii=False)+'\n');n+=1
                break
            else: print('still failing',b['cid'])
    print('retried',len(bad),'groups ->',n,'mentions')
{'retry':retry,'prep':prep,'pilot':pilot,'submit':submit,'status':status,'collect':collect}[sys.argv[1]]()
