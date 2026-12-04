"""Participation, performance, acquisition and discourse links are separate axes."""
import json
from copy import deepcopy
from .shared_mapping import packet

SYSTEM='''你是故事外的交互分析员，读取原文与固定共享内容，建立关系，不扮演角色、不重写事件。
先区分三种不互斥的关系：participants是参与该次经历的角色；performers是实施该范围所述实际言行/思想的角色；acquisitions说明各人实际获得哪部分。同一个人可同时参与、实施、听到、看到；多人可共同经历一个结果，而非各执行一遍行为。系统叙述没有明确实施者时performers可空，不能为了共同经历虚构动作。
directed_to是对谁说/作用于谁，不是全部获取者。links分别用reply回应、continuation延续、supplement补充；可以有多条，不把连续发言都当回答别人，也不把这些关系当因果。若原文不足以判定，留空，不硬连相邻范围。
输出JSON {"events":[{"scope":"已有ID","participants":["实体ID"],"performers":["实体ID"],"directed_to":["实体ID"]或null,"links":[{"target":"已有scope ID","relations":["reply/continuation/supplement"]}],"acquisitions":[{"recipients":["实体ID"],"modes":["self/heard/seen/understood"],"selection":"full/excerpts","excerpts":[{"text":"原文连续片段","content":"仅取得的内容"}]}],"unestablished":["无依据确认任何内容获取的角色ID"]}]}。
每个scope一次，实例列表可扩展；participants、performers、acquisitions可重叠，同人可出现在多个不同范围或方式的获取组。相同范围和方式用接收者集合，不重复生成事件正文。self表示自身经历，不要求一定是执行者；understood表示根据公开交互理解结果，不是窥知私人思想。参与本身不等于获得整条内容。unestablished不代表不知道，若已有部分获取不需再把该人填入全条未知。
full引用共享正文不重写；excerpts只引用该scope原文中实际获得的内容，旁人可获得混合范围中的外显部分而非具体思想。转述人物用{{实体ID}}，引语原词保留；不要把系统真名作为角色获知称呼。正常在场的公开互动按语境判断，不要求每人都有“听见”一句；具体未说思想不共享，叙述者背景不因在场或主体相同就自动成为人物已知。
例：甲对乙提议，丙在旁听，乙答应。甲乙可以共同经历达成约定，乙实施答复，甲乙丙可听到或理解公开结果；三者关系并存，但不意味着三人都实施了乙的答复。又如一句话由同人紧接补充条件，可以supplement或continuation，不必reply。自己说话亦可同时听到，但不要求为凑标签列满所有可能方式。
你的任务只是关系，不修订输入内容、时间或场景。没有依据的关系留空；私人思想可以由本人self获得，旁人不能因为参与同一场景就整条取得。'''

def accept(p,data):
    scopes={s['id']:s for e in p['scenes'] for s in e['scopes']};entities={e['id'] for e in p['entities']}
    if set(data)!={'events'} or not isinstance(data['events'],list):raise ValueError('overlap shape')
    rows=data['events']
    if len(rows)!=len(scopes) or {r['scope'] for r in rows}!=set(scopes):raise ValueError('overlap coverage')
    rows={r['scope']:r for r in rows};roles=[];discourse=[];projections=[];bindings=[];unknown=[];pending=[]
    def ids(value,allowed):
        if not isinstance(value,list) or not set(value)<=allowed:raise ValueError('overlap ids')
        return sorted(set(value))
    for sid,s in scopes.items():
        r=rows[sid]
        if set(r)!={'scope','participants','performers','directed_to','links','acquisitions','unestablished'}:raise ValueError('overlap fields')
        participants=ids(r['participants'],entities);performers=ids(r['performers'],entities)
        directed=None if r['directed_to'] is None else ids(r['directed_to'],entities)
        roles.append(dict(scope=sid,participants=participants,performers=performers,directed_to=directed))
        if not isinstance(r['links'],list) or not isinstance(r['acquisitions'],list):raise ValueError('overlap lists')
        seen_links=set()
        for link in r['links']:
            if set(link)!={'target','relations'} or link['target'] not in set(scopes)-{sid}:raise ValueError('discourse target')
            for rel in ids(link['relations'],{'reply','continuation','supplement'}):
                if (link['target'],rel) not in seen_links:discourse.append(dict(source=sid,target=link['target'],relation=rel));seen_links.add((link['target'],rel))
        undecided=ids(r['unestablished'],entities);acquired=set();canonical={};seen_bindings=set()
        for g in r['acquisitions']:
            if set(g)=={'recipients','modes','selection'} and g['selection']=='full':
                g=dict(g,excerpts=[])
            if set(g)!={'recipients','modes','selection','excerpts'}:raise ValueError('overlap acquisition fields')
            recipients=ids(g['recipients'],entities);modes=ids(g['modes'],{'self','heard','seen','understood'})
            if not recipients or not modes or not isinstance(g['excerpts'],list):raise ValueError('overlap acquisition empty')
            ranges=[]
            if g['selection']=='full':
                if g['excerpts']:raise ValueError('full range')
            elif g['selection']=='excerpts':
                if not g['excerpts']:raise ValueError('empty ranges')
                for ex in g['excerpts']:
                    if set(ex)!={'text','content'} or not all(isinstance(v,str) and v.strip() for v in ex.values()):raise ValueError('range fields')
                    matches=set()
                    for ref in s['source_refs']:
                        start=0
                        while (at:=ref['quote'].find(ex['text'],start))>=0:
                            matches.add((ref['source'],ref['start']+at,ref['start']+at+len(ex['text'])));start=at+1
                    if len(matches)!=1:raise ValueError('range source unresolved')
                    src,lo,hi=next(iter(matches));ranges.append(dict(content=ex['content'],source_ref=dict(source=src,start=lo,end=hi)))
            else:raise ValueError('range selection')
            identity=json.dumps(dict(selection=g['selection'],excerpts=ranges),ensure_ascii=False,sort_keys=True)
            if identity not in canonical:
                pid=f'{sid}:v{len(canonical)+1:02d}';canonical[identity]=pid
                projections.append(dict(id=pid,scope=sid,selection=g['selection'],excerpts=ranges))
            pid=canonical[identity]
            for actor in recipients:
                acquired.add(actor)
                for mode in modes:
                    if (actor,pid,mode) not in seen_bindings:bindings.append(dict(recipient=actor,projection=pid,mode=mode));seen_bindings.add((actor,pid,mode))
        if acquired&set(undecided):raise ValueError('partial acquired vs wholly unestablished')
        for actor in sorted(entities-acquired-set(undecided)):pending.append(dict(scope=sid,actor=actor,reason='missing_acquisition_decision'))
        unknown.append(dict(scope=sid,recipients=undecided))
    projection_index={v['id']:v for v in projections}
    views={}
    for actor in sorted(entities):
        scenes=[]
        for scene in p['scenes']:
            items=[]
            for s in scene['scopes']:
                selected={}
                for b in bindings:
                    if b['recipient']==actor and projection_index[b['projection']]['scope']==s['id']:selected.setdefault(b['projection'],[]).append(b['mode'])
                items.extend(dict(scope=s['id'],projection=pid,modes=sorted(set(modes))) for pid,modes in selected.items())
            scenes.append(dict(scene=scene['id'],items=items))
        views[actor]=scenes
    return dict(schema='overlapping-mapping-v1',shared_scenes=deepcopy(p['scenes']),role_edges=roles,discourse_edges=discourse,projections=projections,acquisition_edges=bindings,views=views,unestablished=unknown,pending=pending,status='pending' if pending else 'candidate')

def audit_legacy(p,old):
    """Retain old meanings without inventing a decomposition of ambiguous own/reply."""
    entities={e['id'] for e in p['entities']};items=[]
    for r in old['events']:
        covered=set(r['unestablished'])|{a for g in r['groups'] for a in g['recipients']}
        items.append(dict(scope=r['scope'],legacy=deepcopy(r),unresolved_own=[g['recipients'] for g in r['groups'] if g['mode']=='own'],legacy_links_need_relation_review=deepcopy(r['responds_to']),missing_acquisition_decisions=sorted(entities-covered)))
    return dict(status='audit_only_not_converted',events=items)
