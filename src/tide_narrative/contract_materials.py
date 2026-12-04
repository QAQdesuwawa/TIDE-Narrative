"""Experimental contract adapter: scoped attribution and explicit entity targets."""
from copy import deepcopy
from . import attributed_materials as base

SYSTEM = '''你是叙事材料调查员。任务是保留原文支持的归属结构，不是生成客观摘要。entities为确认的系统实体，复用其ID，不授予角色知道真名。
每个完整经历可有多个同group记录。记录中区分动作主体、动作对象、说话者、说给谁，以及谁在相信/转述该内容。正文去修辞但保留程度、否定、猜测和原话。
只返回JSON {records:[{id:"r1",group:"g1",kind:"speech/action/expression/thought/affect/background",subject:"实体ID或null",targets:["涉及对象ID"],addressees:["话语收件人ID"],scope:{source:"narrator或实体ID或unknown",parent:"外层记录ID或null",stance:"asserted/uncertain/denied/unestablished"},content:"内容",evidence:[{source:"u编号",quote:"逐字依据"}],name_uses:[{label:"原话称呼",entity:"所指实体ID",use:"self_designation/address/reference"}]}]}。
非speech正文中的人物引用统一写{{实体ID}}，包括宾语，不写系统姓名；这些是本地消费的实体插槽。subject不必重复。直接引语不使用插槽、不改称呼，speech.content必须是证据里实际说出的连续原话。叙述插入与话语分开但同group。非speech的addressees/name_uses为空。
scope表示谁对本条内容作怎样的陈述，不等于谁获知。叙述记录某人说话可为narrator asserted；其声称的内层事件另有记录时归该人物并以parent连外层，不能升级为发生事实。心理视角需结合上下文，可留unknown。不存在内层内容时不强行造嵌套。
name_uses是话语内容的一部分：自报名字/称号、对别人使用称呼、指称第三人都核对原话与上下文，包含回答称号问题时省略的自报。只标本句使用，不复制实体目录。未知指代不猜。公开交流的addressees不等于全部听众。
原文作者背景留background，人物思想留thought，可感知神态语气留expression。时间信息在内容保留；编号不代表全局时间。无需角色记忆、推理说明或额外总结。'''
ACQUISITION=base.ACQUISITION+'''
额外边界：scope是来源承诺，不是客观真假。获取内层陈述须保持其外层来源；看不到/听不到依据就unestablished。content中的实体插槽不用解释为人物已经知道名字。'''

def accept_system(p,d):
    old=deepcopy(d);extra={};ids={e['id'] for e in p['entities']};record_ids={r['id'] for r in d['records']}
    for r in old['records']:
        targets=r.pop('targets');scope=r.pop('scope')
        if not isinstance(targets,list) or any(t not in ids for t in targets):raise ValueError('targets')
        if set(scope)!={'source','parent','stance'} or scope['source'] not in ids|{'narrator','unknown'} or scope['stance'] not in {'asserted','uncertain','denied','unestablished'}:raise ValueError('scope')
        if scope['parent'] is not None and (scope['parent'] not in record_ids or scope['parent']==r['id']):raise ValueError('scope parent')
        extra[r['id']]=dict(targets=targets,scope=scope)
    for key in extra:
        visited=set();current=key
        while current is not None:
            if current in visited:raise ValueError('scope cycle')
            visited.add(current);current=extra[current]['scope']['parent']
    result=base.accept_system(p,old)
    for r in result['records']:r.update(extra[r['id']])
    result['schema']='scoped-materials-v4'
    return result

acquisition_packet=base.acquisition_packet

def accept_acquisition(p,d):
    result=base.accept_acquisition(p,d);lookup={r['id']:r for r in p['records']}
    for cards in result['cards'].values():
        for c in cards:
            r=lookup[c['record']];c['targets']=deepcopy(r['targets']);c['scope']=deepcopy(r['scope'])
            # Keep provenance references without delivering private parent content.
            chain=[];parent=r['scope']['parent']
            while parent is not None:
                outer=lookup[parent];chain.append(dict(record=parent,source=outer['scope']['source'],subject=outer['subject'],kind=outer['kind'],stance=outer['scope']['stance']));parent=outer['scope']['parent']
            c['attribution_chain']=chain
    result['schema']='scoped-acquisition-v4'
    return result
