"""Targeted review of an immutable proposal; deterministic application and reuse."""
from copy import deepcopy
from pathlib import Path
from .pipeline import digest,atomic
from .bundle_transport import expand
from .coreference import call_stage

CHANNELS={'heard':'听到','seen':'看到','read':'读到','unknown':'获取方式未说明'}
SYSTEM='''你是核对叙事材料的案件调查员。输入是原文及上一遍整理提案，只回答指定核对任务，不重写材料。
entities：把实体按实际同一人物分组。每组{canonical:保留ID,members:[包含canonical的实体ID],evidence:[原文u编号]}。全部实体恰好出现一次。不同人不能因同称呼合并；未能确认同人就各自单列。称号与真名的系统同指不表示任何角色知道真名。
responses：每个任务{index,status:confirmed或unknown,reply:[回应内容的aspect ID],responds_to:[被回应内容的aspect ID],evidence:[原文u编号]}。核对语义，不沿用旧from/to方向；只能从该任务候选端点里选，无法成立则unknown且两端为空。由本地把reply装到from、responds_to装到to。不能为通过验收强凑回应。
knowledge：每项{claim,channel:heard/seen/read/unknown,evidence:[原文u编号]}。只判断获取方式，不重新叙述谁知道什么，不输出系统真名。人物实际获得的内容保持原delivered不变。
输出JSON仅entities、responses、knowledge三个数组。保留原文不确定性；参考提案不等于已证实。'''

def packet(payload,proposal):
    d=expand(proposal) if 'schema' in proposal else deepcopy(proposal)
    cs={c['id']:c for c in d['claims']}
    return dict(sources=payload['units'],
      entities=[c for c in d['claims'] if c['kind'] in {'entity','alias'}],
      responses=[dict(index=i,proposal=e,candidates=[cs[k] for k in dict.fromkeys(e['from']+e['to'])])
        for i,e in enumerate(d['discourse']) if e['relation']=='response'],
      knowledge=[c for c in d['claims'] if c['kind']=='knowledge'])

def validate(p,r):
    if set(r)!={'entities','responses','knowledge'}:raise ValueError('review envelope')
    sources={u['id'] for u in p['sources']}
    def proof(x):
        if not isinstance(x.get('evidence'),list) or not x['evidence'] or any(i not in sources for i in x['evidence']):raise ValueError('review evidence')
    entities={c['id'] for c in p['entities'] if c['kind']=='entity'};seen=set()
    for g in r['entities']:
        proof(g);ms=g['members']
        if not ms or len(set(ms))!=len(ms) or g['canonical'] not in ms or set(ms)-entities or seen.intersection(ms):raise ValueError('entity partition')
        seen.update(ms)
    if seen!=entities:raise ValueError('entity coverage')
    tasks={t['index']:t for t in p['responses']};seen=set()
    for x in r['responses']:
        proof(x);i=x['index']
        if i not in tasks or i in seen:raise ValueError('response coverage')
        seen.add(i);allowed={c['id'] for c in tasks[i]['candidates']}
        a,b=x['reply'],x['responds_to']
        if x['status']=='unknown':
            if a or b:raise ValueError('unknown endpoints')
        elif x['status']=='confirmed':
            if not a or not b or len(set(a))!=len(a) or len(set(b))!=len(b) or set(a)&set(b) or (set(a)|set(b))-allowed:raise ValueError('response endpoints')
        else:raise ValueError('response status')
    if seen!=set(tasks):raise ValueError('response coverage')
    targets={c['id'] for c in p['knowledge']};seen=set()
    for x in r['knowledge']:
        proof(x)
        if x['claim'] not in targets or x['claim'] in seen or x['channel'] not in CHANNELS:raise ValueError('knowledge coverage')
        seen.add(x['claim'])
    if seen!=targets:raise ValueError('knowledge coverage')
    return deepcopy(r)

def reduce_review(p,r):
    """Resolve typed alias pointers; quarantine unaddressable channel decisions."""
    out=deepcopy(r);audit=dict(alias_pointers=[],held_knowledge=[],unreviewed_knowledge=[])
    aliases={c['id']:c['value']['entity'] for c in p['entities'] if c['kind']=='alias'}
    for group in out['entities']:
        for key in group['members']:
            if key in aliases:audit['alias_pointers'].append(dict(alias=key,entity=aliases[key]))
        group['members']=list(dict.fromkeys(aliases.get(k,k) for k in group['members']))
        group['canonical']=aliases.get(group['canonical'],group['canonical'])
    targets={c['id']:c for c in p['knowledge']};valid=[];seen=set()
    for row in out['knowledge']:
        if row.get('claim') not in targets:
            audit['held_knowledge'].append(dict(reason='unknown_claim_id',proposal=row));continue
        valid.append(row);seen.add(row['claim'])
    for key,c in targets.items():
        if key not in seen:
            # Unknown is local absence of a usable decision, not an inferred channel.
            valid.append(dict(claim=key,channel='unknown',evidence=list(dict.fromkeys(e['source'] for e in c['evidence']))))
            audit['unreviewed_knowledge'].append(key)
    out['knowledge']=valid
    return validate(p,out),audit

def apply(payload,proposal,review):
    p=packet(payload,proposal);validate(p,review)
    d=expand(proposal) if 'schema' in proposal else deepcopy(proposal)
    mapping={m:g['canonical'] for g in review['entities'] for m in g['members']}
    kept=[]
    for c in d['claims']:
        if c['kind']=='entity' and mapping[c['id']]!=c['id']:continue
        v=c['value']
        for field in ('actor','entity'):
            if field in v:v[field]=mapping.get(v[field],v[field])
        for field in ('participants','about'):
            if field in v:v[field]=list(dict.fromkeys(mapping.get(x,x) for x in v[field]))
        kept.append(c)
    d['claims']=kept
    channels={x['claim']:x['channel'] for x in review['knowledge']}
    for c in kept:
        if c['id'] in channels:c['value']['acquisition']=CHANNELS[channels[c['id']]]
    reviewed={x['index']:x for x in review['responses']};edges=[];held=[]
    for i,e in enumerate(d['discourse']):
        if i in reviewed:
            x=reviewed[i]
            if x['status']=='unknown':held.append(dict(index=i,proposal=e,reason='semantic_relation_unresolved'));continue
            e['from']=deepcopy(x['reply']);e['to']=deepcopy(x['responds_to'])
        edges.append(e)
    d['discourse']=edges
    return d,dict(mapping=mapping,held=held,review=deepcopy(review),proposal_hash=digest(proposal),packet_hash=digest(p),status='model_reviewed_not_human_verified')

def run(payload,proposal,output,complete):
    p=packet(payload,proposal)
    # Identity decisions depend on this evidence scope; unchanged scope never re-infers.
    directory=Path(output)/digest([SYSTEM,p])
    atomic(directory/'packet.json',p)
    reduced,metrics=call_stage(SYSTEM,p,directory,complete,lambda x:reduce_review(p,x),max_tokens=4000)
    r,reduction=reduced
    d,audit=apply(payload,proposal,r)
    audit['reduction']=reduction
    atomic(directory/'applied.json',d);atomic(directory/'audit.json',audit)
    return d,audit,metrics
