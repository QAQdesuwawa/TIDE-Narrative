"""Second-pass reading contract; local provenance restoration, no extra acquisition call."""
from copy import deepcopy
from .pipeline import digest

SYSTEM = '''你是故事外的案件分析员，完成第二轮主体与经历整理。第一轮已经给出场景与时间，沿连续材料理解，不重新拆章。不扮演人物。
entities是系统人物索引，names不意味着其他角色知道这些真名。scenes内passages是连续阅读材料；id仅供回指，不抄原文或填写出处。保留重要提议、回应、条件、变化和具体思想。动作语气附在相关内容，不逐个细节拆事件；同一场景保持完整往来。公开叙述和具体私人理由可以在同一经历中，但内容获取范围不同则用不同scope表达，不能把私人理由跟动作整包给旁人。没具体内容的思索不虚构思想。
每个scope写清谁做/说/想、实际内容及获得者。acquisitions只针对该scope的content，不针对其全部引用原文。来源引用可以包含更宽上下文。角色自己经历用self，听到用heard，看到用seen，依据公开信息理解用understood；可多选。同场正常交谈无需逐人写明听见，但前一场的人不自动在后一场。无依据确认获取的人不列，省略不是断言其不知道。主体和获得者不是互斥。说过不等于内容真实，系统姓名不等于角色获知。
输出JSON {"scenes":[{"scene":"输入场景id","scopes":[{"actor":"实体id或null","forms":["speech/action/thought/narration/uncertain中的适用项"],"about_time":["current/past/future/hypothetical/unknown中的适用项"],"content":"保义内容，叙述人物用{{实体id}}，实际引语里的称呼保留","sources":["本场景passage id"],"acquisitions":[{"observer":"实体id","modes":["self/heard/seen/understood中的适用项"]}]}]}]}。
按材料先后列出，不编事件时间；过去、计划、假设分别保留。无需新增编号、字符位置、原文引文、心理数值或跨章因果边。content是系统材料，引用原文是证据上下文，不是直接交付角色的正文。'''

def prepare(original):
    archive=deepcopy(original)
    units={u['id']:u for u in archive['units']}
    packet=dict(entities=[dict(id=e['id'],names=e['names']) for e in archive['entities']],scenes=[])
    for s in archive['scenes']:
        packet['scenes'].append(dict(id=s['id'],context=s['account'],
          time_notes=[{k:v for k,v in n.items() if k in ('account','placement','relation_to_scene')} for n in s['time_notes']],
          passages=[dict(id=k,text=units[k]['text']) for k in s['units']]))
    return packet,archive

def accept(archive,data):
    if data.get('type')=='json_object':data={k:v for k,v in data.items() if k!='type'}
    if set(data)!={'scenes'}:raise ValueError('second pass envelope')
    scenes={s['id']:s for s in archive['scenes']};entities={e['id'] for e in archive['entities']};units={u['id']:u for u in archive['units']}
    if len(data['scenes'])!=len(scenes) or {r['scene'] for r in data['scenes']}!=set(scenes):raise ValueError('scene coverage')
    output=[]
    for row in data['scenes']:
        if set(row)!={'scene','scopes'} or not row['scopes']:raise ValueError('scene fields')
        scopes=[]
        for i,s in enumerate(row['scopes']):
            if set(s)!={'actor','forms','about_time','content','sources','acquisitions'}:raise ValueError('scope fields')
            if s['actor'] is not None and s['actor'] not in entities:raise ValueError('actor')
            for k,allowed in [('forms',{'speech','action','thought','narration','uncertain'}),('about_time',{'current','past','future','hypothetical','unknown'})]:
                if not isinstance(s[k],list) or not s[k] or set(s[k])-allowed:raise ValueError(k)
            if not isinstance(s['content'],str) or not s['content'].strip():raise ValueError('content')
            if not isinstance(s['sources'],list) or not s['sources'] or set(s['sources'])-set(scenes[row['scene']]['units']):raise ValueError('source binding')
            seen=set()
            for a in s['acquisitions']:
                if set(a)!={'observer','modes'} or a['observer'] not in entities or a['observer'] in seen:raise ValueError('acquisition observer')
                seen.add(a['observer'])
                if not a['modes'] or set(a['modes'])-{'self','heard','seen','understood'}:raise ValueError('modes')
                if 'self' in a['modes'] and a['observer']!=s['actor']:raise ValueError('self actor')
            refs=[dict(source=k,start=units[k]['start'],end=units[k]['end'],quote=units[k]['text']) for k in dict.fromkeys(s['sources'])]
            scopes.append(dict(deepcopy(s),id=f"{row['scene']}:r{i+1:03d}",source_refs=refs,links=[],acquisition_status='model_proposed',evidence_scope='context_not_delivered_content'))
        output.append(dict(id=row['scene'],scopes=scopes))
    return dict(schema='second-pass-compact-v1',scenes=output,personal_memory=False,parent_digest=digest(archive))
