"""One immutable occurrence catalogue, separate address and acquisition edges."""
from copy import deepcopy
import json

SYSTEM='''你是故事外的交互分析员。输入是原文及已整理的共享内容；不扮演人物，不重写共享事件。
任务分成两种关系：directed_to说明这次言行对谁说/作用于谁；responds_to引用它回应的已有scope。二者不等于获取者，也不等于因果。无明确指向可null，不适用可[]。不能因为对甲说就认为只甲听到，不能把对甲说误成附和甲；缺失的前文事件不能硬指给现有scope。
groups描述这份内容怎样被各角色获得：获得同一范围且方式相同的角色合在recipients里，不逐人重复生成内容。自身实际言行思想可own，他人话语heard、外显表现seen、共同视听both。正常公开交谈按连续语境判断在场人可获取，不要求作者逐人重述听见；有私语/遮蔽/离场等则按实际范围判断。具体未说思想不交给旁人，作者背景和系统真名也不自动成为人物知情。
输出JSON {"events":[{"scope":"已有ID","directed_to":["实体ID"]或null,"responds_to":["已有scope ID"]或null,"groups":[{"recipients":["实体ID"],"mode":"own/heard/seen/both","selection":"full/excerpts","excerpts":[{"text":"原文连续片段","content":"仅该范围的保义内容"}]}],"unestablished":["尚不能证明获取的实体ID"]}]}。
每个scope一次，每个角色在该scope中恰好分到一组或unestablished，未证明获得不代表不知道。full只引用现有content，excerpts=[]；混合范围只选实际获得的部分，具体思想与外显动作可同源但不能整包交付。excerpts.text来自该scope出处，转述人物统一用{{实体ID}}，引语原话不换；系统名只用于定位，不能写成角色获知的称呼。局部内容只生成一次供整组引用。own需要主体相符，作者对人物的背景不因actor相同就全选own。
例：甲心里担忧，对乙说“明天再来”，丙正常在旁。共享话语scope一次，directed_to=[乙]，获取组可[乙,丙] heard，[甲] own；思想scope只甲own。若某混合范围包含思想和外显表情，旁人只引用外显部分，不整条复制。背景是内容属性，不是私密标签；某人说自己的过去，听众可以听到这份说法，但不自动证实它。
内部已标关系原样保留；此任务不补未提供的accompanies/background_for，不把它们与交互指向混用。不改变时间，不重新切经历。'''

def packet(source,materials):
    return dict(entities=deepcopy(source['entities']),units=deepcopy(source['units']),scenes=deepcopy(materials['scenes']))

def accept(p,data):
    if set(data)!={'events'} or not isinstance(data['events'],list):raise ValueError('mapping shape')
    scopes={s['id']:s for e in p['scenes'] for s in e['scopes']};entities={e['id'] for e in p['entities']}
    rows=data['events']
    if len(rows)!=len(scopes) or {r['scope'] for r in rows}!=set(scopes):raise ValueError('mapping coverage')
    byid={r['scope']:r for r in rows};edges=[];projections=[];bindings=[];unknown=[]
    for sid,s in scopes.items():
        r=byid[sid]
        if set(r)!={'scope','directed_to','responds_to','groups','unestablished'}:raise ValueError('mapping fields')
        for field,valid in [('directed_to',entities),('responds_to',set(scopes)-{sid})]:
            if r[field] is not None and (not isinstance(r[field],list) or not set(r[field])<=valid):raise ValueError('mapping references')
        if not isinstance(r['unestablished'],list) or len(r['unestablished'])!=len(set(r['unestablished'])) or not set(r['unestablished'])<=entities or not isinstance(r['groups'],list):raise ValueError('mapping unknown')
        used=set(r['unestablished']); canonical={}
        edges.append(dict(scope=sid,directed_to=deepcopy(r['directed_to']),responds_to=deepcopy(r['responds_to'])))
        for g in r['groups']:
            if set(g)!={'recipients','mode','selection','excerpts'} or g['mode'] not in {'own','heard','seen','both'}:raise ValueError('mapping group')
            recipients=g['recipients']
            if not isinstance(recipients,list) or not recipients or len(recipients)!=len(set(recipients)) or not set(recipients)<=entities or used&set(recipients):raise ValueError('duplicate/invalid recipient')
            used.update(recipients)
            if g['mode']=='own' and any(a!=s['actor'] for a in recipients):raise ValueError('mapping own actor')
            if not isinstance(g['excerpts'],list):raise ValueError('mapping excerpts')
            excerpt_refs=[]
            if g['selection']=='full':
                if g['excerpts']:raise ValueError('mapping full')
            elif g['selection']=='excerpts':
                if not g['excerpts']:raise ValueError('mapping empty range')
                for ex in g['excerpts']:
                    if set(ex)!={'text','content'} or not all(isinstance(v,str) and v.strip() for v in ex.values()):raise ValueError('mapping excerpt fields')
                    matches={}
                    for ref in s['source_refs']:
                        start=0
                        while (at:=ref['quote'].find(ex['text'],start))>=0:
                            key=(ref['source'],ref['start']+at,ref['start']+at+len(ex['text']))
                            matches[key]=dict(source=key[0],start=key[1],end=key[2]);start=at+1
                    if len(matches)!=1:raise ValueError('mapping excerpt unresolved')
                    excerpt_refs.append(dict(content=ex['content'],source_ref=next(iter(matches.values()))))
            else:raise ValueError('mapping selection')
            identity=json.dumps(dict(selection=g['selection'],excerpts=excerpt_refs),ensure_ascii=False,sort_keys=True)
            if identity not in canonical:
                pid=f'{sid}:v{len(canonical)+1:02d}';canonical[identity]=pid
                projections.append(dict(id=pid,scope=sid,selection=g['selection'],excerpts=excerpt_refs))
            bindings.append(dict(projection=canonical[identity],recipients=list(recipients),mode=g['mode']))
        if used!=entities:raise ValueError('mapping missing recipient')
        unknown.append(dict(scope=sid,recipients=list(r['unestablished'])))
    views={a:[dict(scene=e['id'],items=[dict(scope=s['id'],projection=b['projection'],mode=b['mode']) for s in e['scopes'] for b in bindings if b['projection'].startswith(s['id']+':v') and a in b['recipients']]) for e in p['scenes']] for a in sorted(entities)}
    return dict(schema='shared-mapping-v1',shared_scenes=deepcopy(p['scenes']),address_edges=edges,projections=projections,acquisition_edges=bindings,unestablished=unknown,views=views,status='candidate')

def regroup_legacy(p,legacy):
    """Exact equivalent grouping only; never infer addressees from recipients."""
    out=[]
    for e in p['scenes']:
        for s in e['scopes']:
            grouped={};unknown=[]
            for a in legacy['audit']:
                if a['scope']!=s['id']:continue
                d=a['decision']
                if d['selection']=='none':unknown.append(a['observer']);continue
                key=json.dumps(d,sort_keys=True,ensure_ascii=False)
                grouped.setdefault(key,dict(d,recipients=[]))['recipients'].append(a['observer'])
            out.append(dict(scope=s['id'],directed_to=None,responds_to=None,groups=list(grouped.values()),unestablished=unknown))
    return dict(events=out)
