"""Local claim bindings; model fills named slots, never generates claim IDs."""
from copy import deepcopy
from pathlib import Path
from .pipeline import digest,atomic
from .coreference import call_stage
from .bundle_review import CHANNELS

SYSTEM='''你是叙事材料获取方式核对员。人物对应和事件已经整理，不重新识别人物或重写经历。tasks各项是本地固定的待填槽：recipient_key只是系统定位，不证明任何角色知道真名；delivered是这次真正得到的原文；support与sources用于判断通过什么方式得到。
只返回一个JSON对象，其键与tasks完全相同，每个值为{"channel":"heard|seen|read|unknown","evidence":["原文编号"]}。填写所有槽，不能输出claim、姓名、描述或重新编号。不是数组；无论输出键的顺序怎样，都归属同名输入槽。channel只判断听到、看到、读到或未说明，证据不足保留unknown；引用实际提供的原文。系统知道身份不授予人物知道身份，不改写delivered。'''

def build(payload,proposal):
    tasks={};bindings={}
    for c in proposal['claims']:
        if c['kind']!='knowledge':continue
        slot=f'slot_{len(tasks)+1}'
        bindings[slot]=c['id'];v=c['value']
        tasks[slot]=dict(recipient_key=v['actor'],at=v['at'],delivered=deepcopy(v['delivered']),support=deepcopy(c['evidence']))
    return dict(tasks=tasks,sources=deepcopy(payload['units'])),bindings

def validate(packet,data):
    if not isinstance(data,dict) or set(data)!=set(packet['tasks']):raise ValueError('named slot coverage')
    sources={s['id'] for s in packet['sources']}
    for row in data.values():
        if not isinstance(row,dict) or set(row)!={'channel','evidence'} or row['channel'] not in CHANNELS:raise ValueError('slot fields')
        if not isinstance(row['evidence'],list) or not row['evidence'] or any(not isinstance(s,str) or s not in sources for s in row['evidence']):raise ValueError('slot evidence')
    return deepcopy(data)

def apply(payload,proposal,data):
    packet,bindings=build(payload,proposal);validate(packet,data)
    result=deepcopy(proposal);claims={c['id']:c for c in result['claims']}
    for slot,cid in bindings.items():claims[cid]['value']['acquisition']=CHANNELS[data[slot]['channel']]
    return result,dict(bindings=bindings,decisions=deepcopy(data),proposal_hash=digest(proposal),packet_hash=digest(packet))

def run(payload,proposal,output,complete):
    packet,bindings=build(payload,proposal)
    folder=Path(output)/digest([SYSTEM,packet,bindings])
    atomic(folder/'bindings.json',bindings);atomic(folder/'packet.json',packet)
    data,metrics=call_stage(SYSTEM,packet,folder,complete,lambda r:validate(packet,r),max_tokens=1600)
    result,audit=apply(payload,proposal,data)
    atomic(folder/'applied.json',result);atomic(folder/'audit.json',audit)
    return result,audit,metrics
