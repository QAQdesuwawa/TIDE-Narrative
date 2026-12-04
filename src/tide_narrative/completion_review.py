"""Explicit review status; candidate enumeration never asserts a semantic edge."""
from copy import deepcopy
from itertools import combinations
from .overlapping_mapping import accept as assemble

SYSTEM='''你是故事外的交互核对员。原文、共享内容和参与/实施关系已提供，本次只核对获取范围与内容关系，不重写事件，不改角色参与或实施。
本地已列acquisition_tasks和relation_tasks，任务ID只是定位。关系任务的a/b只是比较对象，不暗示相邻、有关系或因果。读取整段上下文，不把场景在场等于获知思想。
完成标准：confirmed=已核且有依据；no_evidence=已核但本材料没有足够依据，不等于现实不存在；unjudged=没完成判断。必须逐个任务返回，不能用空列表代替没做过。没有关系不硬连。
输出JSON {"acquisitions":{"A任务ID":{"status":"confirmed/no_evidence/unjudged","modes":["self/heard/seen/understood"],"selection":"full/excerpts/none","excerpts":[{"text":"该scope实际可获得的连续原文","content":"仅此范围保义内容"}]}},"relations":{"R任务ID":{"status":"confirmed/no_evidence/unjudged","edges":[{"direction":"a_to_b/b_to_a","relations":["reply/continuation/supplement"]}]}}}。
获取confirmed时modes可多选，full引用现有正文不重写且excerpts空，部分获取选excerpts；非confirmed用modes空、selection=none、excerpts空。主体自身经历可self，共同参与结果可以understood，不要求都是实施者。正常在场公开交谈可据语境heard/seen，不用作者逐人写听见；具体未说思想不能交给他人，作者背景不自动给任何人。混合范围中外显动作仍可局部取得，不能因整段含思想就漏掉。转述人物用{{实体ID}}，引用原话不换，系统真名不变成已知称呼。
关系confirmed时至少一条edge；非confirmed时edges空。a_to_b表示a这份内容回应/延续/补充b，反之亦然。同一人的连续表达可continuation，增加条件或说明可supplement；真正答复先前内容才reply。可同时成立多个关系，不要求三选一。不要因为都在一个场景或主题相似就连边。没有必要为达到完成率强行confirmed。
原内容与关系可有局部不明确，只对有依据的部分作判断。所有获得同一内容的人最终引用共享内容，本次不生成角色口吻或新剧情。'''

def packet(source,materials,old):
    aq={};rq={}
    for scene in materials['scenes']:
        for s in scene['scopes']:
            for actor in source['entities']:
                aq[f'A{len(aq)+1:03d}']=dict(scope=s['id'],observer=actor['id'])
        for a,b in combinations(scene['scopes'],2):
            rq[f'R{len(rq)+1:03d}']=dict(a=a['id'],b=b['id'])
    return dict(entities=deepcopy(source['entities']),units=deepcopy(source['units']),scenes=deepcopy(materials['scenes']),role_edges=deepcopy(old['role_edges']),acquisition_tasks=aq,relation_tasks=rq)

def accept(p,data):
    if set(data)!={'acquisitions','relations'}:raise ValueError('completion shape')
    statuses={'confirmed','no_evidence','unjudged'};decisions={};edges=[];missing=[]
    for category,tasks in [('acquisitions',p['acquisition_tasks']),('relations',p['relation_tasks'])]:
        rows=data[category]
        if not isinstance(rows,dict) or not set(rows)<=set(tasks):raise ValueError('completion unknown task')
        decisions[category]={}
        for tid,task in tasks.items():
            if tid not in rows:
                decisions[category][tid]=dict(status='unjudged',reason='missing_output');missing.append(tid);continue
            r=rows[tid];status=r.get('status')
            if status not in statuses:raise ValueError('completion status')
            if category=='acquisitions':
                if set(r)!={'status','modes','selection','excerpts'}:raise ValueError('acquisition review fields')
                if status!='confirmed' and (r['modes'] or r['selection']!='none' or r['excerpts']):raise ValueError('unconfirmed acquisition')
                if status=='confirmed' and (not r['modes'] or r['selection'] not in {'full','excerpts'}):raise ValueError('confirmed acquisition')
            else:
                if set(r)!={'status','edges'} or not isinstance(r['edges'],list):raise ValueError('relation review fields')
                if (status=='confirmed')!=bool(r['edges']):raise ValueError('relation evidence status')
                for edge in r['edges']:
                    if set(edge)!={'direction','relations'} or edge['direction'] not in {'a_to_b','b_to_a'} or not isinstance(edge['relations'],list) or not edge['relations'] or not set(edge['relations'])<={'reply','continuation','supplement'}:raise ValueError('relation review edge')
                    a,b=(task['a'],task['b']) if edge['direction']=='a_to_b' else (task['b'],task['a'])
                    edges.extend(dict(source=a,target=b,relation=rel,task=tid) for rel in set(edge['relations']))
            decisions[category][tid]=deepcopy(r)
    roles={r['scope']:r for r in p['role_edges']};events=[]
    for scene in p['scenes']:
        for s in scene['scopes']:
            role=roles[s['id']];groups=[];no_evidence=[]
            for tid,task in p['acquisition_tasks'].items():
                if task['scope']!=s['id']:continue
                r=decisions['acquisitions'][tid]
                if r['status']=='confirmed':groups.append(dict(recipients=[task['observer']],modes=r['modes'],selection=r['selection'],excerpts=r['excerpts']))
                elif r['status']=='no_evidence':no_evidence.append(task['observer'])
            events.append(dict(scope=s['id'],participants=role['participants'],performers=role['performers'],directed_to=role['directed_to'],links=[],acquisitions=groups,unestablished=no_evidence))
    result=assemble(p,dict(events=events))
    result['discourse_edges']=edges;result['review']=decisions;result['missing_outputs']=missing
    result['status']='pending' if any(r['status']=='unjudged' for rows in decisions.values() for r in rows.values()) else 'candidate'
    return result

def audit_legacy(p,old):
    proj={x['id']:x for x in old['projections']};out={}
    for tid,t in p['acquisition_tasks'].items():
        found=[deepcopy(b) for b in old['acquisition_edges'] if b['recipient']==t['observer'] and proj[b['projection']]['scope']==t['scope']]
        explicit=any(t['observer'] in r['recipients'] for r in old['unestablished'] if r['scope']==t['scope'])
        out[tid]=dict(task=t,legacy_bindings=found,status='legacy_positive' if found else ('legacy_unestablished' if explicit else 'unjudged'))
    return dict(acquisitions=out,relations={tid:dict(task=t,status='unjudged',reason='old empty links did not attest review') for tid,t in p['relation_tasks'].items()})
