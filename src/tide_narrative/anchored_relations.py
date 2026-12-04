"""Fix the subject of each relation task; model chooses its referent only."""
from copy import deepcopy

SYSTEM='''你是故事外的交互分析员，只核对重要内容的衔接，不重写事件、不判断角色知情。
每个任务有固定的this_content（本条内容）及candidates（可核对对象）。你只填本条针对/补充/延续哪条，不能交换主语。候选不代表相关，相邻不自动连边；无需把所有内容串满。
输出JSON {"tasks":{"任务ID":{"status":"reviewed/unjudged","replies_to":["本条回应的先前内容ID"],"continues":["本条接着往下表达的内容ID"],"supplements":["本条为之增加条件/说明的内容ID"]}}}。
reviewed表示已经比较该任务候选，三个列表空表示已核无足够依据；unjudged表示没判断，三个列表必须空。缺项不能当已核。三个关系可并存，不硬做单选。
例：内容甲说“可以合作”，内容乙接着说“但只限周末”。核对乙时supplements填甲；核对甲不能因乙后来补充了它而填乙。本条是动作主体，对象始终是被本条回应/延续/补充的内容。实际答复提议才replies_to；同一表达继续可continues，增加限制条件可supplements。
关注具体思想、重要提议与回应、接受拒绝、关键行动、条件和结果。普通表情停顿不必建立关系；已有提议与答应能表达完整结果，不必再把重复旁白逐项连满。事件先后不是因果，叙述顺序也不是自动的回应/延续依据。不同人的思想与言语、作者背景不因靠在一起就属于同一表达。
读取完整原文与共享范围。编号只是定位，选择关系必须依据内容，不能仅按编号大小。不要针对普通细节凑关系，也不要生成解释、心理数值、个人记忆。'''

def packet(source,materials):
    tasks={}
    for scene in materials['scenes']:
        for scope in scene['scopes']:
            tasks[f'T{len(tasks)+1:03d}']=dict(this_content=scope['id'],candidates=[s['id'] for s in scene['scopes'] if s['id']!=scope['id']])
    return dict(entities=deepcopy(source['entities']),units=deepcopy(source['units']),scenes=deepcopy(materials['scenes']),tasks=tasks)

def accept(p,data):
    if isinstance(data,dict) and set(data)=={'type','tasks'} and data['type']=='json_object':
        data=dict(tasks=data['tasks'])
    if set(data)!={'tasks'} or not isinstance(data['tasks'],dict) or not set(data['tasks'])<=set(p['tasks']):raise ValueError('anchored tasks')
    decisions={};edges=[];outside=[]
    known=({s['id'] for scene in p['scenes'] for s in scene['scopes']}
           if 'scenes' in p else {t['this_content'] for t in p['tasks'].values()})
    for tid,task in p['tasks'].items():
        if tid not in data['tasks']:
            decisions[tid]=dict(status='unjudged',reason='missing_output');continue
        row=data['tasks'][tid]
        if set(row)!={'status','replies_to','continues','supplements'} or row['status'] not in {'reviewed','unjudged'}:raise ValueError('anchored fields')
        for field,kind in [('replies_to','reply'),('continues','continuation'),('supplements','supplement')]:
            targets=row[field]
            if not isinstance(targets,list) or not set(targets)<=known-{task['this_content']}:raise ValueError('anchored target')
            if row['status']=='unjudged' and targets:raise ValueError('unjudged links')
            edges.extend(dict(source=task['this_content'],target=target,relation=kind,task=tid) for target in sorted(set(targets)))
            outside.extend(dict(task=tid,target=target,reason='known_source_outside_local_candidate_list') for target in sorted(set(targets)-set(task['candidates'])))
        decisions[tid]=deepcopy(row)
    return dict(schema='anchored-relations-v1',decisions=decisions,edges=edges,outside_candidates=outside,status='pending' if any(r['status']=='unjudged' for r in decisions.values()) else 'candidate')

def audit_old(old):
    # Preserve old source/target conventions literally; never flip by timestamps.
    return [dict(edge=deepcopy(e),plain_reading=f"{e['source']} {e['relation']} {e['target']}",status='needs_semantic_review_no_auto_flip') for e in old['discourse_edges']]
