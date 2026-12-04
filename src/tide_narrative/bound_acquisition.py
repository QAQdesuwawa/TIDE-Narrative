"""Source-bound acquisition proposals, with explicit per-observer work and ID-only rendering."""
from copy import deepcopy
import re

SYSTEM='''你是故事外的交互分析员，根据连续原文核对各角色实际获得了什么，不扮演人物。
scenes保留完整经历；forms是粗分类。具体内心理由可以与公开言行共存一段，并不表示所有人都知道全段。同场正常交谈可听到回答、看到公开表现，无需原文逐人重复写听见看见。主体自己的经历包括自己的思想与实际说做的部分。没写具体想法的附带思索、神态和语气可随公开言行保留。
本地已将目标范围的原文列为evidence_fragments。它们只是引用切片，不是新事件，也没有预先判断公开或私密；相邻片段可共同选取。review_tasks每一项固定一个observer和scope，必须逐项核对。不需重新填写人物、范围、引文或偏移，不把某一任务的内容移给另一任务。
对每个接收者选择其真正取得的片段：自身经历self，听见heard，看见seen，依据公开信息理解understood。具体思想不因同段有动作就一起交给别人；也不能因此丢掉可听可见的部分。作者描述和系统真名不是角色知情。没依据就unestablished，不等于断言不知道；不能把没做的任务当已核对。
输出JSON {"decisions":{"D001":{"status":"acquired","modes":["self/heard/seen/understood"],"fragments":["F001"],"parts":[{"entity":"已有实体ID"},{"text":"仅对应所选内容的言行或思想描述"},{"quote":"包含完整引语的片段ID"}]},"D002":{"status":"unestablished"}}}。
fragments只能用任务allowed_fragments。原文由本地绑定，不抄引文、不造编号。parts是实际交付给该角色的内容，实体叙述用entity项，普通描述用text项，实际原话用quote项引用已选择的、完整带引号的片段。parts可有任意多项，不必凑齐三种。不要在text里写人物系统姓名或重抄引语；引用原话里的称呼由本地保真。entity只是系统定位，本地另按角色当时获知的称呼呈现。描述不能补回未选的私人理由、真名或背景。某个范围无具体思想就不虚构；部分获取仍保留公开内容，不把整段判成未获知。
只输出所有review_tasks的结果；不建新事件、不重新拆章、不推算心理数值、不反推角色称呼获知。'''

def build_packet(packet):
    result=deepcopy(packet);result.pop('acquisition_tasks',None)
    fragments={};tasks={}
    for scene in result['scenes']:
        for scope in scene['scopes']:
            allowed=[]
            for ref in scope['source_refs']:
                # Syntactic source handles only: no semantic labels or event splits.
                for m in re.finditer(r'[^，。！？；：…\n]+(?:[，。！？；：…]+[”’」』]*)?|[，。！？；：…]+[”’」』]*',ref['quote']):
                    if not m.group().strip():continue
                    fid=f'F{len(fragments)+1:03d}'
                    fragments[fid]=dict(scope=scope['id'],text=m.group(),source_context=ref['quote'],source_ref=dict(source=ref['source'],start=ref['start']+m.start(),end=ref['start']+m.end(),quote=m.group()))
                    allowed.append(fid)
            for entity in result['entities']:
                tasks[f'D{len(tasks)+1:03d}']=dict(observer=entity['id'],scope=scope['id'],scene=scene['id'],allowed_fragments=allowed,occurrence_sources=list(dict.fromkeys(r['source'] for r in scope['source_refs'])))
    result['evidence_fragments']=fragments;result['review_tasks']=tasks
    return result

def accept(packet,data):
    if isinstance(data,dict) and data.get('type')=='json_object':data={k:v for k,v in data.items() if k!='type'}
    if not isinstance(data,dict) or set(data)!={'decisions'} or not isinstance(data['decisions'],dict) or not set(data['decisions'])<=set(packet['review_tasks']):raise ValueError('bound decision identifiers')
    entities={e['id'] for e in packet['entities']};deliveries=[];unknown=[];pending=[]
    for tid,task in packet['review_tasks'].items():
        if tid not in data['decisions']:pending.append(tid);continue
        row=data['decisions'][tid]
        if row=={'status':'unestablished'}:unknown.append(tid);continue
        if set(row)!={'status','modes','fragments','parts'} or row['status']!='acquired':raise ValueError('bound acquisition fields')
        if not isinstance(row['fragments'],list) or not row['fragments'] or not set(row['fragments'])<=set(task['allowed_fragments']):raise ValueError('unbound acquisition evidence')
        if not isinstance(row['modes'],list) or not row['modes'] or not set(row['modes'])<={'self','heard','seen','understood'}:raise ValueError('bound modes')
        if not isinstance(row['parts'],list) or not row['parts']:raise ValueError('bound content empty')
        for part in row['parts']:
            if set(part)=={'entity'}:
                if part['entity'] not in entities:raise ValueError('unbound narrative entity')
            elif set(part)=={'text'}:
                if not isinstance(part['text'],str) or not part['text'].strip():raise ValueError('empty description')
            elif set(part)=={'quote'}:
                if part['quote'] not in row['fragments']:raise ValueError('quote not selected')
                text=packet['evidence_fragments'][part['quote']]['text'].strip()
                if not ((text.startswith('“') and text.endswith('”')) or (text.startswith('「') and text.endswith('」'))):raise ValueError('quote is not a complete quoted source fragment')
            else:raise ValueError('bound content part')
        selected=[f for f in task['allowed_fragments'] if f in row['fragments']]
        deliveries.append(dict(task=tid,observer=task['observer'],scope=task['scope'],modes=row['modes'],parts=deepcopy(row['parts']),source_refs=[deepcopy(packet['evidence_fragments'][f]['source_ref']) for f in selected],quoted_parts={p['quote']:packet['evidence_fragments'][p['quote']]['text'] for p in row['parts'] if 'quote' in p},status='candidate'))
    return dict(deliveries=deliveries,unestablished=unknown,pending=pending,name_knowledge_created=False)

def render(delivery, registry=None, bindings=None):
    """No system-name lookup. Only existing per-observer identity proofs allow labels."""
    out=[];bindings=bindings or {}
    for part in delivery['parts']:
        if 'entity' in part:
            entity=part['entity'];binding=bindings.get(entity)
            if registry is not None and binding:
                view=registry.views[binding['view']]
                if view['entity']!=entity:raise ValueError('identity view belongs to different entity')
                out.append(registry.resolve(delivery['observer'],delivery['scope'],binding['view'],binding['name']))
            else:out.append('{{'+entity+'}}')
        elif 'quote' in part:out.append(delivery['quoted_parts'][part['quote']])
        else:out.append(part['text'])
    return ''.join(out)

def recover_legacy_evidence(packet,data):
    """Audit old proposals independently; an invalid excerpt doesn't erase valid evidence.

    Does not grant character knowledge or approve old free-form name rendering.
    """
    from .acquisition_review import accept_keyed
    if data.get('type')=='json_object':data={k:v for k,v in data.items() if k!='type'}
    kept=[];held=[]
    for tid,row in data['tasks'].items():
        if tid not in packet['acquisition_tasks']:raise ValueError('unknown legacy task')
        for gi,group in enumerate(row['acquisitions']):
            chunks=[None] if group['selection']=='full' else group.get('excerpts',[])
            for ei,excerpt in enumerate(chunks):
                proposal=deepcopy(group)
                if excerpt is not None:proposal['excerpts']=[excerpt]
                try:
                    parsed=accept_keyed(packet,{'tasks':{tid:{'acquisitions':[proposal],'unestablished':[]}}})
                    kept.append(dict(task=tid,group=gi,excerpt=ei,proposal=proposal,projections=parsed['projections'],acquisition_edges=parsed['acquisition_edges'],presentation_status='requires_reviewed_entity_mentions'))
                except ValueError as exc:held.append(dict(task=tid,group=gi,excerpt=ei,proposal=proposal,error=str(exc)))
    return dict(recovered=kept,held=held,semantic_approval=False,name_knowledge_created=False)

SYSTEM_SELECTION = '''你是故事外的交互分析员，根据连续原文判断每个角色实际取得了哪些内容，不扮演人物。
scenes保留完整经历，scope可同时包含具体内心理由、公开言行和神态。forms是粗分类，不是整段获取许可。同场正常交谈可以听到回答、看到公开表现，无需原文逐人重复写听见看见。也要结合场景判断谁仍在场，不能因为某个人在本章出现过就判其听到了另一场景的对话。
具体私人思想只给本人；旁人仍取得其中可听可见的部分，不因同段有内心理由就丢掉公开内容。没有具体思想内容的附带思索和语气可随公开表现保留，不补造内心。主体取得自己的完整言行及思想。系统名字出现在原文不表示旁人知道真名；这里仅作系统定位，姓名呈现由本地另用已核对的实体指向与知情记录处理。
evidence_fragments是本地原文切片编号，只用于定位，不是新事件，没有预判公开私密。review_tasks每项固定observer、scope与allowed_fragments。逐项选取该角色实际获得的片段，结合完整场景原文而非只看切片。每片的source_context保留原句作用范围：裁掉归属、否定或假设前缀，不会改变后面内容原本是谁想的、谁说的以及是否发生。occurrence_sources定位目标这一次发生的位置；按该位置判断当时在场与获取路径，不能把原先交谈过但已分开的角色沿用为当前听众。多个片段可共同表示一次完整表达。获取方式self/heard/seen/understood可多选，understood不能用来取得未说的私人理由。
只输出JSON {"decisions":{"D001":{"status":"acquired","modes":["seen"],"fragments":["F001","F002"]},"D002":{"status":"unestablished"}}}。逐项完成本地review_tasks；没依据确认获得用unestablished，不等于断言不知道。不抄引文、不改写内容、不另写姓名或解释，不生成新编号。所有原文、主体和引用位置由本地绑定。'''

def accept_selection(packet,data):
    if isinstance(data,dict) and data.get('type')=='json_object':data={k:v for k,v in data.items() if k!='type'}
    if set(data)!={'decisions'} or not isinstance(data['decisions'],dict) or not set(data['decisions'])<=set(packet['review_tasks']):raise ValueError('selection task ids')
    result=dict(deliveries=[],unestablished=[],pending=[],name_knowledge_created=False)
    for tid,task in packet['review_tasks'].items():
        if tid not in data['decisions']:result['pending'].append(tid);continue
        row=data['decisions'][tid]
        if row=={'status':'unestablished'}:result['unestablished'].append(tid);continue
        if set(row)!={'status','modes','fragments'} or row['status']!='acquired':raise ValueError('selection fields')
        if not isinstance(row['fragments'],list) or not row['fragments'] or not set(row['fragments'])<=set(task['allowed_fragments']):raise ValueError('selection source')
        if not isinstance(row['modes'],list) or not row['modes'] or not set(row['modes'])<={'self','heard','seen','understood'}:raise ValueError('selection modes')
        refs=[deepcopy(packet['evidence_fragments'][fid]['source_ref']) for fid in task['allowed_fragments'] if fid in row['fragments']]
        result['deliveries'].append(dict(task=tid,observer=task['observer'],scope=task['scope'],modes=row['modes'],source_refs=refs,status='candidate'))
    return result

def render_selected(delivery, reviewed_mentions, registry=None, bindings=None):
    """Apply explicit reviewed source-span bindings, never search/replace system aliases.

    Caller supplies reviewed mention coverage per source fragment. Missing coverage
    is pending, not permission to expose the raw system text.
    """
    result=[];bindings=bindings or {}
    for ref in delivery['source_refs']:
        key=(ref['source'],ref['start'],ref['end'])
        if key not in reviewed_mentions:raise ValueError('source mention coverage not reviewed')
        edits=[]
        for mention in reviewed_mentions[key]:
            lo=mention['start']-ref['start'];hi=mention['end']-ref['start']
            if not 0<=lo<hi<=len(ref['quote']) or ref['quote'][lo:hi]!=mention['text']:raise ValueError('source mention span mismatch')
            if mention['role']=='quote':continue
            if mention['role']!='narrative':raise ValueError('source mention role')
            entity=mention['entity'];label='{{'+entity+'}}';binding=bindings.get(entity)
            if registry is not None and binding:
                if registry.views[binding['view']]['entity']!=entity:raise ValueError('name binding entity mismatch')
                label=registry.resolve(delivery['observer'],delivery['scope'],binding['view'],binding['name'])
            edits.append((lo,hi,label))
        edits.sort()
        if any(a[1]>b[0] for a,b in zip(edits,edits[1:])):raise ValueError('overlapping source mentions')
        end=0;parts=[]
        for lo,hi,label in edits:parts.extend([ref['quote'][end:lo],label]);end=hi
        parts.append(ref['quote'][end:]);result.append(''.join(parts))
    return ''.join(result)
