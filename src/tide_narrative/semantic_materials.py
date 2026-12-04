"""Experimental predicate/argument materials; acquisition remains a separate pass."""
from copy import deepcopy
from . import faceted_materials as delivery

SYSTEM = '''你是分析叙事材料的调查员。输入是小说原文，不是人物共同收到的消息。此次只整理系统材料，不判断角色获知，不重写成角色记忆。
围绕原文中的行为或状态组织：发生什么、哪些实体以什么角色参与、哪些描述只是修饰。相关行为共享group；不为每个形容词新造事件。思考与说话可以同时发生且同组，但不是同一内容归属。保留程度、否定、猜测、时间表达。修饰不必判成独立心理或神态；原文没写心理原因就不补。
只返回JSON {records:[{id:"r1",group:"g1",predicate:"行为或状态",participants:[{role:"主体/对象/接收者/其他原文支持角色",entity:"已确认实体ID或null",mention:"原文称呼"}],modifiers:["修饰行为的原文信息"],channel:"speech/internal/external/narration/unresolved",content:"说话/内心的内容；外部行为可空字符串",scope:{source:"narrator或实体ID或unknown",parent:null,stance:"asserted/uncertain/denied/unestablished"},evidence:[{source:"u编号",quote:"逐字依据"}],name_uses:[{label:"引语称呼",entity:"实体ID",use:"self_designation/address/reference"}],unresolved:["仅列原文未能确定的语义关系"]}]}。
participants承载全部人物引用，复用entities，不重新认人。predicate与modifiers写谓语/修饰，不重复人名；有复杂人物引用的content用{{实体ID}}。mention只留原文称呼用于定位，不表示角色认识真名。
speech的content必须是实际说出的连续原话，不能改其中人称或称呼。叙述插入另存同group。internal只保存明确的内心过程或内容；描述“思索”不等于知道思索的具体答案。external保存外显行为及方式；narration保存作者背景说明。归属未明用unresolved，保留已有内容，不强判为外显或内心。
scope是内容的陈述来源，不是获知者列表。人物声称/猜想的内容不升级为事实；有内层记录时parent指其外层说话/思想记录，不强造内层。name_uses仅标speech中实际用出的称呼及对象；其他为空。编号只是引用，不能制造时间顺序。无需解释推理或摘要。'''
ACQUISITION = delivery.ACQUISITION
decode = delivery.decode

def accept_system(p, d):
    kinds = dict(speech='speech', internal='thought', external='action', narration='background', unresolved='background')
    ids = {e['id'] for e in p['entities']}
    converted=[]; structures={}; pending=[]
    for r in d['records']:
        if set(r)!={'id','group','predicate','participants','modifiers','channel','content','scope','evidence','name_uses','unresolved'}:
            raise ValueError('semantic record fields')
        if r['channel'] not in kinds: raise ValueError('channel')
        for field in ('modifiers','unresolved'):
            if not isinstance(r[field],list) or any(not isinstance(x,str) for x in r[field]): raise ValueError(field)
        if not isinstance(r['predicate'],str) or not r['predicate'].strip() or not isinstance(r['content'],str): raise ValueError('predicate/content')
        if not isinstance(r['participants'],list): raise ValueError('participants')
        for a in r['participants']:
            if set(a)!={'role','entity','mention'} or a['entity'] not in ids|{None} or not isinstance(a['role'],str) or not isinstance(a['mention'],str): raise ValueError('participant')
        subjects=[a['entity'] for a in r['participants'] if a['role']=='主体']
        if len(subjects)>1: raise ValueError('multiple subjects require explicit structure')
        subject=subjects[0] if subjects else None
        # Serialize references, never substitute a system name for a character label.
        roles='；'.join(a['role']+'='+('{{'+a['entity']+'}}' if a['entity'] else '未明确') for a in r['participants'])
        text=r['content'] if r['channel']=='speech' else '；'.join(x for x in [roles,r['predicate'],'、'.join(r['modifiers']),r['content']] if x)
        converted.append(dict(id=r['id'],group=r['group'],kind=kinds[r['channel']],subject=subject,targets=[a['entity'] for a in r['participants'] if a['role']!='主体' and a['entity']],addressees=[a['entity'] for a in r['participants'] if a['role']=='接收者' and a['entity']] if r['channel']=='speech' else [],scope=r['scope'],content=text,evidence=r['evidence'],name_uses=r['name_uses']))
        structures[r['id']]=deepcopy(r)
        if r['channel']=='unresolved': pending.append(r['id'])
    s=delivery.accept_system(p,dict(records=converted))
    s.update(schema='semantic-materials-v1',semantic_records=structures,pending=pending)
    return s

def acquisition_packet(s):
    p=delivery.acquisition_packet(s)
    p['analysis_context']['semantic_records']=deepcopy(s['semantic_records'])
    # Unresolved material stays available to the analyst, not asserted as ignorance.
    for rid in s['pending']:
        if rid in p['records']: p['analysis_context']['narrator_records'][rid]=p['records'].pop(rid)
    for t in p['tasks'].values(): t['record_ids']=[r for r in t['record_ids'] if r not in s['pending']]
    p['pending']=list(s['pending'])
    return p

def accept_acquisition(p,d):
    result=delivery.accept_acquisition(p,d)
    for cards in result['cards'].values():
        for c in cards:
            r=p['analysis_context']['semantic_records'][c['record']]
            c['semantics']=dict(predicate=r['predicate'],modifiers=deepcopy(r['modifiers']),participants=[dict(role=a['role'],entity=a['entity']) for a in r['participants']],unresolved=deepcopy(r['unresolved']))
    result['pending']=list(p['pending'])
    return result
