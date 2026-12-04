"""Continuous chapter scopes with reversible source offsets, no semantic inference."""
from copy import deepcopy
from hashlib import sha256


def build_scope(archive, quote, locator, context=None):
    units=archive['units'];text='';mapping=[]
    for unit in units:
        if unit.get('temporary_scope'):continue
        if text:text+='\n'
        start=len(text);text+=unit['text']
        mapping.append({'source':unit['id'],'start':start,'end':len(text)})
    found=locator(text,quote)
    if found['status']!='located':return None,found['status']
    start,end=found['spans'][0][0],found['spans'][-1][1]
    selected=[m for m in mapping if m['start']<end and m['end']>start]
    if len(selected)<2:return None,'unlocated'
    if context is not None:
        i=mapping.index(selected[0])
        if i==0:return None,'unlocated'
        prev=mapping[i-1]
        if locator(text[prev['start']:prev['end']],context)['status']!='located':return None,'unlocated'
    base=selected[0]['start'];finish=selected[-1]['end']
    key='continuous:'+sha256(repr([(m['source'],m['start'],m['end']) for m in selected]).encode()).hexdigest()[:20]
    return {'id':key,'text':text[base:finish],'temporary_scope':True,
            'mapping':[dict(m,start=m['start']-base,end=m['end']-base) for m in selected]},'located'


def project_records(nodes,rows,blocks,units,times):
    scopes={k:v for k,v in units.items() if v.get('temporary_scope')}
    def parts_by_source(record):
        groups={}
        for part in record['parts']:
            for m in scopes[record['source']]['mapping']:
                a=max(part['start'],m['start']);b=min(part['end'],m['end'])
                if a<b:
                    start=a-m['start'];end=b-m['start'];uid=m['source']
                    groups.setdefault(uid,[]).append({'start':start,'end':end,'text':units[uid]['text'][start:end]})
        return groups
    def split(record):
        if record['source'] not in scopes:return [deepcopy(record)]
        result=[]
        for uid,parts in parts_by_source(record).items():
            row=deepcopy(record);row.update(id=record['id']+':'+uid,source=uid,parts=parts,
                continuous_scope=record['source'],range_group=record['id'])
            if 'time_context' in row:row['time_context']=deepcopy(times.get(uid,{}))
            result.append(row)
        return result
    node_groups={n['id']:split(n) for n in nodes}
    new_nodes=[]
    for n in nodes:
        for item in node_groups[n['id']]:
            parent=n.get('parent')
            if parent in node_groups:
                options=node_groups[parent]
                item['parent']=next((x['id'] for x in options if x['source']==item['source']),options[0]['id'])
                item['parent_parts']=[x['id'] for x in options]
            new_nodes.append(item)
    new_rows=[]
    for row in rows:
        for item in split(row):
            core=row.get('core_ref')
            if core in node_groups:
                item['core_ref']=next(x['id'] for x in node_groups[core] if x['source']==item['source'])
            new_rows.append(item)
    new_blocks=[]
    for block in blocks:
        if block['source'] in scopes:
            for m in scopes[block['source']]['mapping']:
                new_blocks.append(dict(block,source=m['source'],continuous_scope=block['source']))
        else:new_blocks.append(block)
    return new_nodes,new_rows,new_blocks,scopes


def extend_scope(archive, source, core_quotes, locator):
    """Join explicitly cited adjacent sources within the original scene only."""
    raw=[u for u in archive['units'] if not u.get('temporary_scope')]
    all_units={u['id']:u for u in archive['units']}
    original=all_units[source]
    seeds=[m['source'] for m in original['mapping']] if original.get('temporary_scope') else [source]
    positions={u['id']:i for i,u in enumerate(raw)}
    lo=min(positions[u] for u in seeds);hi=max(positions[u] for u in seeds)
    scenes=[set(s['units']) for s in archive.get('scenes',[]) if set(seeds)<=set(s['units'])]
    if len(scenes)!=1:return None,[]
    allowed=scenes[0];chapter='';mapping=[]
    for i,u in enumerate(raw):
        if chapter:chapter+='\n'
        start=len(chapter);chapter+=u['text'];mapping.append((start,len(chapter)))
    candidates=[]
    for quote in core_quotes:
        if locator(original['text'],quote)['status']!='unlocated':continue
        found=locator(chapter,quote)
        if found['status']!='located':continue
        a,b=found['spans'][0][0],found['spans'][-1][1]
        indices=[i for i,(x,y) in enumerate(mapping) if x<b and y>a]
        if indices and all(raw[i]['id'] in allowed for i in indices):candidates.append((min(indices),max(indices),quote))
    evidence=[];changed=True
    while changed:
        changed=False
        for a,b,q in candidates:
            if a<=hi+1 and b>=lo-1 and (a<lo or b>hi):
                if not all(raw[i]['id'] in allowed for i in range(min(lo,a),max(hi,b)+1)):continue
                lo=min(lo,a);hi=max(hi,b);evidence.append(q);changed=True
    if not evidence:return None,[]
    text='';mapped=[]
    for u in raw[lo:hi+1]:
        if text:text+='\n'
        start=len(text);text+=u['text'];mapped.append({'source':u['id'],'start':start,'end':len(text)})
    key='continuous:'+sha256(repr([(m['source'],m['start'],m['end']) for m in mapped]).encode()).hexdigest()[:20]
    return {'id':key,'text':text,'temporary_scope':True,'mapping':mapped},evidence
