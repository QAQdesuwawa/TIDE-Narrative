"""Source-bound actions inside an experience; no model rewrite of quotations."""
from copy import deepcopy
from . import semantic_materials as base
from .quote_locator import locate

SYSTEM='''你是叙事材料调查员。小说原文是分析材料，不是角色收到的消息。第一步只还原原文表达的行为及其内容归属，角色获知在第二步判断。
组织单位是experience，其中actions可有多个行为。每个action绑定一个核心谓语及其自己的内容范围。不同谓语共享主体或同时发生，不等于共享内容或获取方式。动作不是修饰：方式、程度、否定等才挂在modifiers。思想过程、说话、肢体动作可留在同一次experience，不需变成独立经历。
只输出JSON {experiences:[{id:"g1",actions:[{id:"r1",predicate:"一个核心行为/状态",cue:[{source:"u编号",quote:"标明该行为的原词"}],participants:[{role:"主体/对象/接收者/其他角色",entity:"既有实体ID或null",mention:"原文称呼"}],modifiers:[{text:"只描述本行为的修饰",evidence:[{source:"u编号",quote:"原词"}]}],channel:"speech/internal/external/narration/unresolved",content_spans:[{source:"u编号",quote:"该行为引出的原文内容"}],scope:{source:"narrator或实体ID或unknown",parent:null,stance:"asserted/uncertain/denied/unestablished"},name_uses:[{label:"话语称呼",entity:"既有实体ID",use:"self_designation/address/reference"}],unresolved:[]}]}]}。
cue证明什么行为发生；content_spans说明该行为的内容。引导词及上下文决定内容属于说话还是思想，冒号和引号帮助定位。只写思考过程而没交代想什么时，internal的content_spans=[]，不能借邻近话语补思想。speech的content_spans只取实际说出的原话，可有被叙述隔开的多个连续片段；不要拼写整段新台词。外部行为通常content_spans=[]，其对象在participants。叙述背景可以content_spans保留原信息。每个行为自己的修饰独立绑定；肢体动作不能塞进话语修饰，思想不能塞进外显修饰。
participants复用已确认ID；predicate和修饰不重写人名，复杂实体引用用{{实体ID}}。系统名字只用于定位，不等于角色认识真名。引语原话保持，不替换人称称号。遇到询问和回答结合后文核对对象；name_uses记录原话实际使用称呼，不复制姓名目录。
scope是内容陈述来源，不是角色获知；narration仅表示作者背景说明，不是所有作者描写的行为。人物思考用internal，外显行为及神态用external。无法确定的关系留unresolved，不补动机、时间或知情。只给整理结果，不给推理说明。'''
ACQUISITION=base.ACQUISITION
decode=base.decode

def accept_system(p,d):
    if set(d)!={'experiences'}: raise ValueError('bound experiences contract')
    sources={u['id']:u['text'] for u in p['units']}
    def check(refs):
        if not isinstance(refs,list): raise ValueError('source references')
        for e in refs:
            if set(e)!={'source','quote'} or e['source'] not in sources or locate(sources[e['source']],e['quote'])['status']!='located': raise ValueError('bound span not located')
    records=[];bindings={};groups=set();pending_names=[]
    for g in d['experiences']:
        if set(g)!={'id','actions'} or g['id'] in groups: raise ValueError('experience fields/id')
        groups.add(g['id'])
        for a in g['actions']:
            if set(a)!={'id','predicate','cue','participants','modifiers','channel','content_spans','scope','name_uses','unresolved'}: raise ValueError('action fields')
            check(a['cue']);check(a['content_spans'])
            if not a['cue']: raise ValueError('missing action cue')
            mods=[];evidence=deepcopy(a['cue']+a['content_spans'])
            for m in a['modifiers']:
                if set(m)!={'text','evidence'} or not isinstance(m['text'],str): raise ValueError('modifier fields')
                check(m['evidence'])
                if not m['evidence']: raise ValueError('modifier without source')
                mods.append(m['text']);evidence.extend(m['evidence'])
            # Each actual speech span remains a separate deliverable reference;
            # same action/experience binding is retained, no text concatenation.
            spans=a['content_spans']
            if a['channel']=='speech' and not spans: raise ValueError('speech needs content span')
            chunks=spans if a['channel']=='speech' else [None]
            for i,chunk in enumerate(chunks):
                rid=a['id'] if len(chunks)==1 else a['id']+':'+str(i+1)
                if rid in bindings: raise ValueError('duplicate action/span id')
                content=chunk['quote'] if chunk else '；'.join(e['quote'] for e in spans)
                names=[]
                for n in a['name_uses']:
                    if set(n)!={'label','entity','use'}: raise ValueError('name fields')
                    if n['entity'] is None:
                        pending_names.append(dict(action=a['id'],**deepcopy(n)))
                    elif not chunk or n['label'] in content: names.append(n)
                records.append(dict(id=rid,group=g['id'],predicate=a['predicate'],participants=a['participants'],modifiers=mods,channel=a['channel'],content=content,scope=a['scope'],evidence=evidence,name_uses=names,unresolved=a['unresolved']))
                bindings[rid]=dict(action=a['id'],cue=deepcopy(a['cue']),content_spans=deepcopy([chunk] if chunk else spans),modifiers=deepcopy(a['modifiers']))
    s=base.accept_system(p,dict(records=records))
    s.update(schema='bound-actions-v1',action_bindings=bindings,original_experiences=deepcopy(d['experiences']),pending_names=pending_names)
    return s

def acquisition_packet(s):
    p=base.acquisition_packet(s)
    p['analysis_context']['action_bindings']=deepcopy(s['action_bindings'])
    p['analysis_context']['pending_names']=deepcopy(s['pending_names'])
    return p

def accept_acquisition(p,d):
    r=base.accept_acquisition(p,d)
    r['pending_names']=deepcopy(p['analysis_context']['pending_names'])
    for cards in r['cards'].values():
        for c in cards:
            # Source spans remain analyst evidence, never a second personal text.
            c['action']=p['analysis_context']['action_bindings'][c['record']]['action']
            # Analyst uncertainty may mention identities not acquired by this actor.
            # Keep it in semantic_records, not in the character's experience.
            c['semantics'].pop('unresolved',None)
    return r
