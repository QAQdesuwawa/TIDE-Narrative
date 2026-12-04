"""Source batches and grounded material export. No PetLab dependency."""
import hashlib, json, re, os, time, urllib.request
from pathlib import Path

from .experience import VERSION as V6, parse_experiences
from .measurement_material import VERSION as V7, parse_material
from .anchored_material import VERSION as V8, parse_anchored
from .rough_material import VERSION as V9, parse_rough
from .scene_material import VERSION, SYSTEM, parse_scene

def digest(value):
    return hashlib.sha256(json.dumps(value,ensure_ascii=False,sort_keys=True).encode()).hexdigest()

def atomic(path, value):
    path=Path(path);path.parent.mkdir(parents=True,exist_ok=True)
    temp=path.with_suffix(path.suffix+'.tmp')
    temp.write_text(json.dumps(value,ensure_ascii=False,indent=2),encoding='utf-8');os.replace(temp,path)

def batches(source, limit=6000):
    if limit<100:raise ValueError('batch limit must be >=100')
    units=[]
    for match in re.finditer(r'[^\r\n]+',source):
        a,b=match.span()
        if not source[a:b].strip():continue
        for start in range(a,b,limit):
            end=min(b,start+limit)
            units.append({'id':f'u{len(units)+1:04d}','start':start,'end':end,'text':source[start:end],
                          'technical_split':b-a>limit})
    result=[];chunk=[];size=0
    for unit in units:
        heading=bool(re.match(r'^(?:#{1,6}\s|第.{1,20}[章节回卷])',unit['text'].strip()))
        if chunk and (size+len(unit['text'])>limit or heading):
            result.append(chunk);chunk=[];size=0
        chunk.append(unit);size+=len(unit['text'])
    if chunk:result.append(chunk)
    return result

def parse(content, units, contract_version=None):
    if not isinstance(content,str) or not content.strip():raise ValueError('empty model output')
    raw=content.strip()
    if raw.startswith('```'):
        raw=re.sub(r'^```(?:json)?\s*','',raw);raw=re.sub(r'\s*```$','',raw)
    obj=json.loads(raw)
    # The request owns the contract version; a model need not echo this local constant.
    # Only the exact versioned top-level shape is eligible, and explicit wrong versions still fail.
    if contract_version in (V7,V6) and isinstance(obj,dict) and set(obj)=={'events','before','overlap','unresolved'}:
        obj={'schema':contract_version,**obj}
    if contract_version==V8 and isinstance(obj,dict) and set(obj)=={'events','anchors','before','overlap','unresolved'}:
        obj={'schema':V8,**obj}
    if contract_version==V9 and isinstance(obj,dict) and set(obj)=={'materials'}:
        obj={'schema':V9,**obj}
    if contract_version==VERSION and isinstance(obj,dict) and set(obj)=={'materials','scenes'}:
        obj={'schema':VERSION,**obj}
    if isinstance(obj,dict) and "schema" in obj:
        if obj["schema"]==VERSION:return parse_scene(obj,units)
        if obj["schema"]==V9:return parse_rough(obj,units)
        if obj["schema"]==V8:return parse_anchored(obj,units)
        if obj["schema"]==V7:return parse_material(obj,units)
        return parse_experiences(obj, units)
    if set(obj)!={'events','before','overlap','coverage','unresolved'}:raise ValueError('top-level fields')
    if any(not isinstance(obj[k],list) for k in obj):raise ValueError('arrays required')
    lookup={u['id']:u for u in units};ids=[];records=[];rows=[]
    for event in obj['events']:
        if set(event)!={'id','time','material','anchors'}:raise ValueError('event fields')
        identity=event['id']
        if not isinstance(identity,str) or not identity or identity in ids:raise ValueError('event identity')
        if not isinstance(event['time'],str):raise ValueError('time label')
        ids.append(identity);row=event['material']
        if not isinstance(row,dict) or not set(row)<= {'原事件指向','原事件片段'}:raise ValueError('material fields')
        if '原事件指向' in row and (not isinstance(row['原事件指向'],list) or any(not isinstance(x,str) for x in row['原事件指向'])):raise ValueError('targets')
        parts=row.get('原事件片段');anchors=event['anchors']
        if not isinstance(parts,list) or not parts or not isinstance(anchors,list) or len(parts)!=len(anchors):raise ValueError('parts/anchors')
        spans=[]
        for i,(part,anchor) in enumerate(zip(parts,anchors),1):
            if not isinstance(part,dict) or not set(part)<= {'片段','材料性质','记录主体','说话者','原文','直接证明'}:raise ValueError('fragment fields')
            kind=part.get('材料性质');who='说话者' if kind=='话语记录' else '记录主体'
            if kind not in {'动作记录','表现记录','话语记录','现场记录','当时的内在想法'}:raise ValueError('kind')
            if type(part.get('片段')) is not int or part['片段']!=i or not isinstance(part.get(who),str) or not part[who]:raise ValueError('fragment identity')
            if set(anchor)!={'fragment','unit','quote'} or anchor['fragment']!=i:raise ValueError('anchor fields')
            unit=lookup.get(anchor['unit']);quote=anchor['quote']
            if unit is None or not isinstance(quote,str) or not quote or unit['text'].count(quote)!=1:raise ValueError('unlocated or ambiguous quote')
            text=part.get('原文')
            if not isinstance(text,str) or not text or quote.count(text)!=1:raise ValueError('fragment not uniquely inside quote')
            start=unit['start']+unit['text'].index(quote)+quote.index(text)
            spans.append({'fragment':i,'unit':unit['id'],'span':[start,start+len(text)]})
        records.append({'event_id':identity,'material_index':len(rows),'time':event['time'],'fragment_spans':spans});rows.append(row)
    graph={i:[] for i in ids}
    for pair in obj['before']:
        if not isinstance(pair,list) or len(pair)!=2 or any(x not in graph for x in pair) or pair[0]==pair[1]:raise ValueError('temporal endpoints')
        graph[pair[0]].append(pair[1])
    for item in obj['overlap']:
        if not isinstance(item,dict) or set(item)!={'event','interval_events','evidence'}:raise ValueError('overlap fields')
        if item['event'] not in graph or not isinstance(item['interval_events'],list) or not item['interval_events'] or any(x not in graph or x==item['event'] for x in item['interval_events']):raise ValueError('overlap endpoints')
        if not isinstance(item['evidence'],str) or not item['evidence'] or not any(item['evidence'] in u['text'] for u in units):raise ValueError('overlap evidence')
    active=set();done=set();reach={}
    def visit(x):
        if x in active:raise ValueError('temporal cycle')
        if x in done:return reach[x]
        active.add(x);found=set()
        for y in graph[x]:found.add(y);found.update(visit(y))
        active.remove(x);done.add(x);reach[x]=found;return found
    for x in ids:visit(x)
    for item in obj['overlap']:
        a=item['event'];others=item['interval_events']
        if all(b in reach[a] for b in others) or all(a in reach[b] for b in others):raise ValueError('overlap conflicts with before')
    coverage=obj['coverage']
    if len(coverage)!=len(units) or {c.get('unit') for c in coverage}!=set(lookup):raise ValueError('coverage incomplete/duplicate')
    for c in coverage:
        if set(c)!={'unit','events','note'} or not isinstance(c['events'],list) or any(x not in graph for x in c['events']) or not isinstance(c['note'],str):raise ValueError('coverage fields')
        grounded={r['event_id'] for r in records if any(s['unit']==c['unit'] for s in r['fragment_spans'])}
        if not grounded.issubset(set(c['events'])):raise ValueError('coverage omits anchored event')
    # Deterministic topological display order, not a newly asserted semantic relation.
    ordered=display_order(ids,obj['before'],obj['overlap'])
    index={x:i for i,x in enumerate(ids)}
    records=[records[index[x]] for x in ordered];rows=[rows[index[x]] for x in ordered]
    for i,rec in enumerate(records):rec['material_index']=i
    return {'materials':{'相关记忆（按发生顺序）':rows},'timeline':{'records':records,'before':obj['before'],'overlap':obj['overlap'],'coverage':coverage,'unresolved':obj['unresolved'],'display_order_not_total_time':True}}

def display_order(ids, before, overlap):
    """Topological display with interval placement; adds NO semantic before edges."""
    graph={x:set() for x in ids}
    for a,b in before:graph[a].add(b)
    def reachable(a,b):
        todo=[a];seen=set()
        while todo:
            x=todo.pop()
            if x==b:return True
            if x not in seen:seen.add(x);todo.extend(graph[x])
        return False
    for item in overlap:
        event=item['event'];anchor=item['interval_events'][0]
        if not reachable(event,anchor):graph[anchor].add(event)
    remaining=list(ids);order=[]
    while remaining:
        ready=next((x for x in remaining if not any(x in graph[y] for y in remaining)),None)
        if ready is None:raise ValueError('display ordering cycle')
        remaining.remove(ready);order.append(ready)
    return order

def request(units, model):
    return {'model':model,**({'thinking':{'type':'disabled'}} if model.startswith('deepseek') else {}),'messages':[{'role':'system','content':SYSTEM},{'role':'user','content':json.dumps({'units':[{'id':u['id'],'text':u['text']} for u in units]},ensure_ascii=False)}], 'response_format':{'type':'json_object'},'max_tokens':12000}

def http_complete(payload, endpoint, key):
    data=json.dumps(payload,ensure_ascii=False).encode()
    req=urllib.request.Request((endpoint if endpoint.rstrip('/').endswith('/chat/completions') else endpoint.rstrip('/')+'/chat/completions'),data=data,headers={'Content-Type':'application/json','Authorization':'Bearer '+key})
    with urllib.request.urlopen(req,timeout=120) as response:return json.load(response)

def run(source, output, model, complete, limit=6000, max_calls=3):
    output=Path(output);output.mkdir(parents=True,exist_ok=True)
    batch_list=batches(source,limit)
    fingerprint=digest([VERSION,SYSTEM,source,model,limit])
    manifest=output/'manifest.json'
    if manifest.exists() and json.loads(manifest.read_text(encoding='utf-8'))['fingerprint']!=fingerprint:raise ValueError('workspace inputs changed; use new output directory')
    (output/'source.txt').write_text(source,encoding='utf-8')
    atomic(manifest,{'version':VERSION,'fingerprint':fingerprint,'source_sha256':hashlib.sha256(source.encode()).hexdigest(),'batches':batch_list})
    calls=0;accepted=[]
    for i,units in enumerate(batch_list):
        folder=output/f'batch-{i+1:04d}';folder.mkdir(exist_ok=True)
        payload=request(units,model);atomic(folder/'request.json',payload)
        wirepath=folder/'response.json'
        if wirepath.exists():wire=json.loads(wirepath.read_text(encoding='utf-8'))
        else:
            if calls>=max_calls:break
            start=time.monotonic();wire=complete(payload);calls+=1
            atomic(wirepath,wire);atomic(folder/'timing.json',{'seconds':time.monotonic()-start})
        try:
            if wire['choices'][0].get('finish_reason') not in (None,'stop'):raise ValueError('model did not finish normally')
            parsed=parse(wire['choices'][0]['message']['content'],units,contract_version=VERSION)
        except (ValueError,KeyError,TypeError,IndexError) as err:
            atomic(folder/'error.json',{'type':type(err).__name__,'message':str(err)});raise
        atomic(folder/'accepted.json',parsed)
        if (folder/'error.json').exists():
            # Preserve previous failed validation as history when replaying the same response.
            errors=json.loads((folder/'error.json').read_text(encoding='utf-8'))
            atomic(folder/'previous-validation-error.json',errors)
            (folder/'error.json').unlink()
        accepted.append(parsed)
    result={'complete':len(accepted)==len(batch_list),'accepted_batches':len(accepted),'total_batches':len(batch_list),'new_calls':calls,'cross_batch_alignment':'not implemented; per-batch order only','batches':accepted}
    atomic(output/'result.json',result)
    return result
