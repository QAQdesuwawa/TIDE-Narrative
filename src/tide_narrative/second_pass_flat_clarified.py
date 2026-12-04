"""Clarify existing acquisition and content-time semantics, retaining v13 wire."""
from copy import deepcopy
from .second_pass_flat_text import SYSTEM as OLD_SYSTEM, accept as accept_flat, parse, render, project, prepare

SYSTEM=OLD_SYSTEM.replace(
'时间先后沿记录顺序保留，过去回忆标past，当前回想仍留在当前交互位置，未知时间标unknown。',
'言行和思考在本场景中的先后沿来源及记录顺序保留。时间栏专门表示正文内容谈到的时间：current当前、past过去、future未来、hypothetical假设、unknown未明，可多选；这是内容时间，不是给当前说话或思考另排发生时刻。')
SYSTEM=SYSTEM.replace('时间：时间含义','时间：内容所指时间')
SYSTEM=SYSTEM.replace(
'纯思想以thought和thinker明确归属，本地建立自身internal取得；模型的获取栏判断其他实际取得，如直接对话对象和在场听众。',
'获取栏判断本条内容由哪些角色实际取得，包含行为主体自身和旁人。例如角色感到手指发麻，获取填该角色bodily；旁人看到他放下杯子，另条记录动作及其观察者。纯思想是唯一的本地补全约定：thought与thinker已经明确谁持有该思想，本地建立其internal取得，模型只补这条思想有原文依据的其他取得者。')
SYSTEM=SYSTEM.replace(
'每个取得者获得本条文的全部含义。',
'每个取得者获得本条文的全部含义。完整交互由新段及后续续段共同保存；具体思想、身体感受、公开言行可在同段中分记录，因而保留连续性且各自拥有准确的取得范围。')
SYSTEM=SYSTEM.replace('时间用current/past/future/hypothetical/unknown。','当前说“明天再谈”，时间填future；当前想起“去年修桥”，时间填past。两条当前言行仍按其来源位置保存。单条正文确实同时讲过去与未来，可填past,future。')
# The example announces tomorrow; keep it aligned with the original content-time contract.
SYSTEM=SYSTEM.replace('性质：speech\n时间：current\n获取：b auditory; c auditory','性质：speech\n时间：future\n获取：b auditory; c auditory')
SYSTEM=SYSTEM.replace('例中三份内容仍为同一段', '例中a的担心是具体思想，正文属于a；b和c取得宣布的安排。三份内容仍为同一段')

def accept(archive,text):
    result=accept_flat(archive,text)
    result['schema']='second-pass-flat-text-v14'
    return result

def build_request(previous):
    result=deepcopy(previous)
    result['messages'][0]['content']=SYSTEM
    result.pop('response_format',None)
    return result
