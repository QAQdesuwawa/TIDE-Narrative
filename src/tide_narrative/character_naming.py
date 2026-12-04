"""Entity identity, evidence of name acquisition, and personal rendering are distinct."""
from copy import deepcopy
from .two_stage_materials import acquisition_packet
from .quote_locator import locate
from .pipeline import digest

SYSTEM = '''你是叙事材料调查员，负责核对人物获取的信息。系统材料和实体指代已整理，实体ID直接复用。系统标签仅帮助定位原文中的人，不代表任何角色知道这些名字。
你的职责有两个相连的输出：本段每个人实际获得的内容；本段有证据支持的“此人获知某实体的某个称呼”。不重建实体，不推翻原系统材料。
返回JSON，顶层键与tasks一致，每个任务为{"names":[],"items":[],"unresolved":[]}。
names每条为{entity:既有实体ID,label:原文出现的称呼,at:获知发生的当前材料ID,mode:heard/seen/read/self,evidence:[{source:原文ID,quote:逐字依据}]}。证据要支持接收者获取称呼这件事，不是仅证明作者用过这个名字。自己公开选择称号可以记录self，其他人实际听到可以记录heard。已有prior_names直接复用，不再生成。system_labels不属于prior_names。
items每条为{at:当前材料ID,mode:heard/seen/read/self,parts:[{text:普通内容},{entity:既有实体ID}],evidence:[{source:原文ID,quote:逐字依据}]}。parts按原顺序连成一条保义记录。凡是记录者用来指认人物的词都使用entity段，不在text写人物姓名或称号；本地会按接收者在该时点获得的称呼装配。台词中实际说出的称呼可以在text保留，那是听见的原话，不是记录者给人命名。不必为神态拆碎完整经历。
unresolved仅列需要以后补证的材料ID，不写“人物不知道”之类否定判断。没有获知记录只说明本次材料未建立该获取，不代表人物不知。作者说明仍留系统层，不必分给个人。可见神态、可听语气和人物自己的心理按原文保留；不要因是作者描写就一律认定人物没看见，也不要把他人内心当自己听到。
evidence是审计依据，可含叙述者姓名，最终个人内容是parts，不是整段证词。无需写推理说明或另填ID。'''

def packet(payload, result, prior_names=()):
    p=acquisition_packet(payload,result)
    p['prior_names']=deepcopy(list(prior_names))
    p['contract']='character-name-acquisition-v2'
    return p

def _proof(p, rows):
    sources={u['id']:u['text'] for u in p['sources']}
    if not isinstance(rows,list) or not rows:raise ValueError('missing acquisition evidence')
    out=[]
    for e in rows:
        if set(e)!={'source','quote'} or e['source'] not in sources:raise ValueError('source contract')
        hit=locate(sources[e['source']],e['quote'])
        if hit['status']!='located':raise ValueError('quote '+hit['status'])
        out.append(dict(source=e['source'],spans=hit['spans']))
    return out

def _before(p,a,b):
    if a==b:return True
    edges={}
    for c in p['system_claims'].values():
        if c['kind']!='time':continue
        v=c['value'];x,y=v.get('subject'),v.get('anchor')
        if v.get('relation')=='after':x,y=y,x
        elif v.get('relation')!='before':continue
        if x and y:edges.setdefault(x,set()).add(y)
    pending=[a];seen=set()
    while pending:
        x=pending.pop()
        if x==b:return True
        if x in seen:continue
        seen.add(x);pending.extend(edges.get(x,()))
    return False

def render_legacy(p,actor,at,parts,names):
    text=[];bindings=[]
    for part in parts:
        if 'text' in part:text.append(part['text']);continue
        entity=part['entity']
        choices=[n for n in names if n['actor']==actor and n['entity']==entity and _before(p,n['at'],at)]
        # Concurrent or unorderable alternatives remain explicit, never arbitrary last-write-wins.
        labels=sorted({n['label'] for n in choices})
        label='自己' if actor==entity else (' / '.join(labels) if labels else '那个人')
        text.append(label);bindings.append(dict(entity=entity,label=label,status='self' if actor==entity else 'supported' if labels else 'unestablished'))
    return dict(content=''.join(text),bindings=bindings)


def render(p,actor,at,parts,names):
    """Legacy material compatibility without inventing an alias choice.

    Contextual identity views use identity_presentation; multiple labels here
    mean the old contract lacks a choice, not a name to concatenate.
    """
    text=[];bindings=[]
    for part in parts:
        if 'text' in part:text.append(part['text']);continue
        entity=part['entity']
        labels={n['label'] for n in names if n['actor']==actor and n['entity']==entity and _before(p,n['at'],at)}
        status='self' if actor==entity else 'supported' if len(labels)==1 else 'ambiguous' if labels else 'unestablished'
        label='自己' if actor==entity else next(iter(labels)) if len(labels)==1 else '那个人'
        text.append(label);bindings.append(dict(entity=entity,label=label,status=status))
    return dict(content=''.join(text),bindings=bindings)

def accept(p,data):
    if isinstance(data,dict) and set(data)=={'tasks'}:data=data['tasks']
    if not isinstance(data,dict) or set(data)!=set(p['tasks']):raise ValueError('task coverage')
    ids={t['entity'] for t in p['tasks'].values()};mids=set(p['materials'])
    names=deepcopy(p['prior_names']);items={};pending={};held=[]
    for slot,row in data.items():
        if set(row)!={'names','items','unresolved'} or any(not isinstance(row[k],list) for k in row):raise ValueError('acquisition v2 fields')
        actor=p['tasks'][slot]['entity'];items[actor]=[]
        if any(x not in mids for x in row['unresolved']):raise ValueError('unresolved material reference')
        pending[actor]=[dict(at=x,status='unestablished') for x in row['unresolved']]
        for n in row['names']:
            if set(n)!={'entity','label','at','mode','evidence'} or n['entity'] not in ids or n['at'] not in mids or n['mode'] not in {'heard','seen','read','self'}:raise ValueError('name grant fields')
            if not isinstance(n['label'],str) or not n['label'].strip() or not any(n['label'] in e['quote'] for e in n['evidence']):raise ValueError('name missing in evidence')
            names.append(dict(actor=actor,entity=n['entity'],label=n['label'],at=n['at'],time_semantics='known_at_not_first_acquisition',mode=n['mode'],source_refs=_proof(p,n['evidence'])))
        for item in row['items']:
            if set(item)!={'at','mode','parts','evidence'} or item['at'] not in mids or item['mode'] not in {'heard','seen','read','self'}:raise ValueError('item fields')
            if not isinstance(item['parts'],list) or not item['parts']:raise ValueError('empty parts')
            invalid=False
            for part in item['parts']:
                if set(part)=={'entity'} and part['entity'] in ids:continue
                if set(part)=={'text'} and isinstance(part['text'],str):continue
                invalid=True
            if invalid:
                held.append(dict(actor=actor,reason='ambiguous_content_part',raw=deepcopy(item)))
                continue
            items[actor].append(dict(at=item['at'],mode=item['mode'],parts=deepcopy(item['parts']),source_refs=_proof(p,item['evidence'])))
    cards={a:[dict(**i,**render(p,a,i['at'],i['parts'],names)) for i in rows] for a,rows in items.items()}
    return dict(schema='character-name-acquisition-v2',status='candidate',names=names,cards=cards,unresolved=pending,held=held,packet_hash=digest(p))
