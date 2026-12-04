"""Explicit time references; no dates or causal relations inferred locally."""
from copy import deepcopy
from .measurement_material import SYSTEM as BASE, parse_material, VERSION as V7

VERSION='narrative-anchored-material-v8'
SYSTEM=BASE.replace('四个数组events、before、overlap、unresolved','五个数组events、anchors、before、overlap、unresolved').replace(
    '"time":"本次经历发生时间"','"time":{"anchor":"t1","relation":"within"}').replace(
    '"time":"被述事情自身的时间或未知"','"time":{"anchor":"t1","relation":"before"}')
# Prompt revision is included in the request fingerprint; the v8 wire shape is unchanged.
PROMPT_REVISION='partial-timeline-20261127'
SYSTEM=SYSTEM.replace('【输出结构】','【材料编号与逐步连接】\n这一遍交付的是有编号的经历材料：一部分已有明确时间连接，另一部分暂时散落。这两种都是正常结果；后续读到新证据时再补连接。\n经历用e1、e2等局部编号，供后续引用；编号和数组位置不表示发生先后。本地绑定稳定身份与原文。被述事项留在父经历内部，保留自身的时间信息。\nanchors记录原文能够支持的时间参照，每项为{"id":"t1","label":"原文支持的时间范围，可粗略","sources":["u0001"]}。有适用参照时复用它；没有则数组可空。原文只交代过去，就保留这个粒度，不需要为每件事造一个时间范围。\n父经历和被述事项的time为{"anchor":"参照ID或null","relation":"within/before/after/unknown"}：处于某个范围用within，只知道早于或晚于参照用before或after，无法定位用null和unknown。within不意味着不同经历同时发生。现在想起与所想起的往事各自定位。\nbefore只放原文支持的经历先后。可以是一小段链、多段独立的链，也可以为空。几个往事之间未交代顺序，就保持未连接；有时间范围不必再补成完整链。overlap用于原文明确的重叠，未知先后可留未知。\nunresolved只记录需要后续核对的具体歧义；普通的时间粗略可以直接保留，不必为每处未知另写问题。后续补充关系依据新材料，保留原编号与出处；时间先后本身不是因果。\n\n【输出结构】')

def parse_anchored(obj,units):
    if set(obj)!={'schema','events','anchors','before','overlap','unresolved'} or obj['schema']!=VERSION:raise ValueError('anchored contract')
    lookup={u['id']:u for u in units};anchors={}
    if not isinstance(obj['anchors'],list):raise ValueError('anchors array')
    for a in obj['anchors']:
        if not isinstance(a,dict) or set(a)!={'id','label','sources'}:raise ValueError('anchor fields')
        if not isinstance(a['id'],str) or not a['id'] or a['id'] in anchors:raise ValueError('anchor identity')
        if not isinstance(a['label'],str) or not a['label'].strip() or a['label'].strip()=='同上':raise ValueError('anchor label')
        if not isinstance(a['sources'],list) or not a['sources'] or any(not isinstance(r,str) or r not in lookup for r in a['sources']):raise ValueError('anchor sources')
        anchors[a['id']]={**deepcopy(a),'evidence':[{'unit':r,'span':[lookup[r]['start'],lookup[r]['end']],'原文':lookup[r]['text']} for r in a['sources']]}
    converted={k:deepcopy(v) for k,v in obj.items() if k!='anchors'};converted['schema']=V7
    times={};mentioned={}
    def label(t):
        if not isinstance(t,dict) or set(t)!={'anchor','relation'}:raise ValueError('time reference fields')
        ref=t['anchor'];rel=t['relation']
        if rel=='unknown' and ref is None:return '未知'
        if not isinstance(ref,str) or ref not in anchors or rel not in ('within','before','after'):raise ValueError('time reference')
        return {'within':'处于','before':'早于','after':'晚于'}[rel]+anchors[ref]['label']
    for e in converted['events']:
        times[e['id']]=deepcopy(e['time']);e['time']=label(e['time'])
        for i,p in enumerate(e['parts']):
            for j,m in enumerate(p['mentions']):
                mentioned[e['id'],i,j]=deepcopy(m['time']);m['time']=label(m['time'])
    # Reuse only structure/source checks; no model or semantic rewrite.
    result=parse_material(converted,units);result['schema']=VERSION;result['anchors']=list(anchors.values())
    for e in result['measurement_inputs']:
        e['time']=times[e['id']]
        for i,p in enumerate(e['parts']):
            for j,m in enumerate(p['mentions']):m['time']=mentioned[e['id'],i,j]
    for rec,row in zip(result['timeline']['records'],result['materials']['相关记忆（按发生顺序）']):
        rec['time_ref']=times[rec['event_id']];row['时间引用']=times[rec['event_id']]
        for i,p in enumerate(row['原事件片段']):
            for j,m in enumerate(p['其中提及']):m['time']=mentioned[rec['event_id'],i,j]
    return result
