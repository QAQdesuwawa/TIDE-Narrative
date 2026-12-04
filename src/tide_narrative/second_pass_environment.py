"""Explicit environment subjects and coarse feelings; versioned opt-in."""
from copy import deepcopy
from .second_pass_completion import SYSTEM as BASE,accept as accept_base,project

EXAMPLE="""【新段】
来源：u1
主体：s1:environment environment
性质：narration
时间：current
获取：a visual
文：房间的灯熄灭了。
【续段】
来源：u2
主体：a described
性质：feel
时间：current
获取：a feel
文：{{a}}感到一股难以形容的压迫。
【续段】
来源：u3
主体：a thinker
性质：thought
时间：current
获取：无
文：{{a}}想，必须先找到出口。
【续段】
来源：u4
主体：a performer
性质：speech
时间：current
获取：b auditory
文：{{a}}说：“我们换条路。”
【完成】"""
SYSTEM=BASE.replace('主体：人物ID 职责标签。','主体：输入对象ID 职责标签。每个scene的environment_subject是当地环境对象，写environment；人物仍使用以下职责。').replace('uncertain未明；可多选。','uncertain未明，feel为粗粒度感受；可多选。').replace('visual看到、auditory听到、bodily自身身体感受、','feel直接感受（包括身体、情绪、难归五感的感受），能明确时也可用visual看到、auditory听到、bodily自身身体感受、').replace('重要身体感受填该人物bodily。','感受以原文描述保留，使用feel即可完成；具体想到的命题仍为thought。取得感受的是实际感受者，旁人的所见所闻另按相应内容记录。').replace('格式如下，按来源推进；','phases提供已整理的时间和环境进展，顺着相关阶段理解；本地根据来源关联阶段，输出沿材料推进。环境可保留状态或变化，获取栏仍记录人物。\n格式如下，按来源推进；')
SYSTEM+='\n环境与感受示例（s1:environment为输入环境对象，a、b为人物）：\n'+EXAMPLE+'\n字段中的ID直接写裸ID；正文中的人物指代用{{ID}}。例中b取得公开发言，a的感受和具体思想分别保留。'

def prepare(archive,packet):
    archive=deepcopy(archive);packet=deepcopy(packet)
    archive['semantic_contract']='environment-feel-v22'
    for s in packet['scenes']:s['environment_subject']=s['id']+':environment'
    return archive,packet

def accept(archive,text):
    if archive.get('semantic_contract')!='environment-feel-v22':raise ValueError('contract version')
    result=accept_base(archive,text)
    for scene in result['scenes']:
        original=next(s for s in archive['scenes'] if s['id']==scene['id'])
        scene['environment_subject']=scene['id']+':environment'
        scene['phases']=deepcopy(original.get('phases',[]))
        for scope in scene['scopes']:
            sources={r['source'] for r in scope['source_refs']}
            scope['phase_refs']=[ph['id'] for ph in scene['phases'] if sources.intersection(ph['units'])]
    result['schema']='second-pass-environment-feel-v22'
    return result
