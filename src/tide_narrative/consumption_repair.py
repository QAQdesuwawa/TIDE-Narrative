"""Explicit coverage obligations and append-only recovery of missing bindings."""
from copy import deepcopy
from .interpretation import project,commit,evidence
from .entities import registry
from .quote_locator import locate
from .pipeline import digest

SYSTEM='''你是核对人物经历归属的案件分析调查员。本次不是重写材料，而是修复明确列出的消费映射缺口。
tasks由本地生成；sources含未改写原文；entities为稳定人物ID。人物涉及某事不等于知道整段内容。对self任务，按原文明写的本人心理/行动确认谁能记得哪些片段，允许多人分别拥有不同片段，不把作者介绍或他人内心分给他。对alias任务，将已有同指判断的精确提及绑定到已存在的人物ID，称号关联不授予任何人的知情。无需重判已完成的映射。
只返回JSON对象{"results":[{"task":"输入任务ID","claims":[{"kind":"experience","value":{"actor":"已有人物ID","at":"任务材料ID","acquisition":"原文明写的本人经历方式","delivered":[{"source":"原文source ID","quote":"实际连续原文片段"}]},"evidence":[{"source":"原文source ID","quote":"支持归属的连续原文"}]}],"defer":null}]}。
每个任务恰好一项；无法确定则claims=[]，defer写原因。alias任务的claim.kind=alias，value={entity:已有ID,label:实际称呼,at:该称呼所在材料ID}，同样有evidence。不要输出新人物、新情节或额外任务。原文引用可短，不用为叙述完整增加引号、省略号或括注。只选实际支持的内容。'''

def build(ledger,material_ids):
    v=project(ledger);entities,legacy=registry(v['active']);tasks=[];sources={}
    covered={c['value']['at'] for c in v['active'].values() if c['kind']=='experience' or (c['kind']=='aspect' and c['value']['category'] in {'thought','affect'})}
    def hydrate(mid):
        m=v['materials'][mid];refs=[]
        # Source units are authoritative; cleaned materials are context only.
        for e in m.get('evidence',[]):
            unit=e.get('unit')
            sid=mid.split(':')[0]+':'+unit if unit else None
            if sid in v['materials']:
                sources[sid]=v['materials'][sid]['content'];refs.append(sid)
        return dict(id=mid,content=m['content'],subjects=[legacy.get(x,x) for x in m.get('subjects',[])],sources=refs)
    for mid in material_ids:
        m=v['materials'][mid]
        if m.get('type')=='cleaned' and '内心' in m.get('kinds',[]) and mid not in covered:
            tasks.append(dict(id='self:'+mid,kind='self',material=hydrate(mid)))
    for key,c in v['active'].items():
        if c['kind']!='identity':continue
        val=c['value'];ends=[]
        for side in ('left','right'):
            e=val.get(side)
            if not isinstance(e,dict) or not e.get('material'):continue
            mid=e['material'];mid=key.split(':')[0]+':'+mid if ':' not in mid else mid
            if mid in v['materials']:ends.append(dict(mention=e.get('mention'),material=hydrate(mid)))
        if len(ends)==2 and any(e['material']['id'] in material_ids for e in ends):
            # Explicit prior successful repair marks resolution; names aren't a dedup key.
            if any(key in b['depends'] for x in v['active'].values() if x['kind']=='alias' for b in x['supports']):continue
            tasks.append(dict(id='alias:'+key,kind='alias',prior_claim=key,endpoints=ends))
    return dict(revision=v['revision'],state_hash=digest(ledger),tasks=tasks,
                entities=list(entities.values()),sources=[dict(id=k,content=t) for k,t in sources.items()])

def accept(ledger,payload,data,request_hash,response_hash):
    if payload['state_hash']!=digest(ledger):raise ValueError('stale repair input')
    if set(data)!={'results'}:raise ValueError('repair envelope')
    v=project(ledger);tasks={t['id']:t for t in payload['tasks']};source={s['id']:s['content'] for s in payload['sources']}
    entities={e['id'] for e in payload['entities']};seen=set();claims={};deferred={};audit=[]
    namespace='repair:'+digest([request_hash,response_hash])[:16]
    def fragments(items,allowed):
        out=[]
        for e in items:
            if e['source'] not in allowed:raise ValueError('outside task source')
            loc=locate(source[e['source']],e['quote']);audit.append(dict(source=e['source'],original=e['quote'],**loc))
            if loc['status']!='located':raise ValueError('unlocated repair fragment')
            for a,b in loc['spans']:out.append({**evidence(v['materials'],e['source'],source[e['source']][a:b]),'span':[a,b]})
        if not out:raise ValueError('empty repair evidence')
        return out
    for row in data['results']:
        tid=row['task']
        if tid not in tasks or tid in seen:raise ValueError('repair task coverage')
        seen.add(tid);t=tasks[tid]
        if row.get('defer'):
            if row['claims']:raise ValueError('defer and accept conflict')
            deferred[tid]=row['defer'];continue
        mats=[t['material']] if t['kind']=='self' else [e['material'] for e in t['endpoints']]
        mids={m['id'] for m in mats};allowed={sid for m in mats for sid in m['sources']};pending={}
        try:
            if not row['claims']:raise ValueError('unresolved task without reason')
            for i,c in enumerate(row['claims']):
                expected='experience' if t['kind']=='self' else 'alias'
                if c['kind']!=expected:raise ValueError('repair kind')
                val=deepcopy(c['value']);eid=val.get('actor',val.get('entity'))
                if eid not in entities or val.get('at') not in mids:raise ValueError('repair target')
                es=fragments(c['evidence'],allowed)
                if expected=='experience':val['delivered']=fragments(val['delivered'],allowed)
                elif not val.get('label') or not any(val['label'] in source[sid] for sid in allowed):raise ValueError('alias label absent')
                deps=[t['prior_claim']] if t['kind']=='alias' else []
                pending[namespace+':'+str(len(claims))+':'+str(i)]=dict(kind=expected,value=val,supports=[dict(evidence=es,depends=deps)])
        except ValueError as e:
            deferred[tid]=str(e);continue
        claims.update(pending)
    if seen!=set(tasks):raise ValueError('missing repair task')
    return commit(ledger,transaction=namespace,base=v['revision'],materials={},claims=claims,revoke=[],
                  receipt=dict(reviewer='model_targeted_repair',request_hash=request_hash,response_hash=response_hash,
                               deferred=deferred,locations=audit),binding='consumption-repair-v1')
