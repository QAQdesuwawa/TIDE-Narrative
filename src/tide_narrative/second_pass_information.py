"""Information acquisition channels, independent of involvement in an event."""
from copy import deepcopy
from .second_pass_compact import prepare
from .pipeline import digest
SYSTEM = '''你是故事外的案件分析员，完成第二轮材料整理：沿正文还原重要内容，说明是谁做或想了什么，以及各角色获得了什么信息、通过什么途径。
输入entities用于系统人物定位；scenes的context/time_notes给出场景时间，passages是连续原文及来源id。按交互推进组织episode，segment关联一段或相邻原文，materials持续展开其中有意义的内容。每个material表达一份可整体获得的信息，同一原段可以支持动作、话语、思想、背景等多份材料；动作神态语气随对应公开言行保留，具体思想与解释性背景分别有位置。
每份材料有subjects和got_by。subjects只标明确做了动作或说话的人performer、持有具体思想或推论的人thinker、背景描述涉及的人described；可有多个主体，归属待定或环境描述可为空。got_by记录谁实际获得本份content的完整信息，取得方式modes可选：visual看到；auditory听到；bodily身体接触或身体感受；reading阅读；internal自己的具体思想和内在感受；inferred依据已有信息推断；unspecified原文明确获得但途径未说明。关系可多选，多人可取得同一份内容。
主体与信息取得各自判断。例如“甲乙同时看见灯灭”，材料内容是灯灭，两人均visual取得；“甲乙一起搬桌子”，主体两人都是performer，按正文记录各自视觉或身体感受取得的内容。“甲心想要晚点公布，拍桌说改天谈”，同段展开甲的具体想法（甲internal）及拍桌说话（在场者按visual/auditory取得）。原文只写甲获悉消息，got_by可为甲unspecified；原文只给作者背景说明而角色取得尚不明确，got_by可为空。一个可见动作的记录完成后，同段其余有意义的内容继续展开。
第三人称也可承载角色思想与推论，结合视角与上下文确定；推论在content中保留“某角色推测”的性质。作者背景、概括、评价保存为系统材料，获取关系按正文依据。角色称呼知情以故事中介绍、交谈和揭露为依据。重要提议、回应、具体思想、决定与变化按交互顺序保留，详略随意义安排。
输出JSON {"scenes":[{"scene":"场景id","episodes":[{"segments":[{"sources":["passage id"],"materials":[{"subjects":[{"entity":"实体id","roles":["performer/thinker/described中的适用项"]}],"forms":["speech/action/thought/narration/uncertain中的适用项"],"about_time":["current/past/future/hypothetical/unknown中的适用项"],"content":"本项保义内容，叙述人物用{{实体id}}，引语保留原称呼","got_by":[{"observer":"实体id","modes":["visual/auditory/bodily/reading/internal/inferred/unspecified中的适用项"]}]}]}]}]}]}。
同一项got_by绑定本项content全意，来源段落是共同证据；每份材料就近记录取得者，多个内容可共享来源。回忆内容标past，当前回想仍在当前交互位置。编号、出处、字符位置、存储和版本由本地完成。
'''

def accept(archive,data):
 if data.get('type')=='json_object':data={k:v for k,v in data.items() if k!='type'}
 if set(data)!={'scenes'}:raise ValueError('envelope')
 ids={e['id'] for e in archive['entities']};original={s['id']:s for s in archive['scenes']};units={u['id']:u for u in archive['units']}
 if len(data['scenes'])!=len(original) or {s['scene'] for s in data['scenes']}!=set(original):raise ValueError('scene coverage')
 extended=archive.get('semantic_contract') in {'environment-feel-v22','semantic-ranges-v23'}
 environments={s['id']+':environment' for s in archive['scenes']} if extended else set()
 scenes=[]
 for sc in data['scenes']:
  if set(sc)!={'scene','episodes'} or not sc['episodes']:raise ValueError('episodes')
  scopes=[];episodes=[]
  for en,ep in enumerate(sc['episodes']):
   if set(ep)!={'segments'} or not ep['segments']:raise ValueError('segments')
   eid=f"{sc['scene']}:e{en+1:03d}";keys=[];groups=[];edges=[]
   for seg in ep['segments']:
    if set(seg)!={'sources','materials'} or not seg['sources'] or not seg['materials'] or set(seg['sources'])-set(original[sc['scene']]['units']):raise ValueError('source group')
    refs=[dict(source=k,start=units[k]['start'],end=units[k]['end'],quote=units[k]['text']) for k in dict.fromkeys(seg['sources'])];group=[]
    for m in seg['materials']:
     if set(m)!={'subjects','forms','about_time','content','got_by'}:raise ValueError('material fields')
     subject_ids=set()
     for s in m['subjects']:
      if set(s)!={'entity','roles'} or s['entity'] not in ids|environments or s['entity'] in subject_ids or not s['roles'] or set(s['roles'])-({'environment'} if s['entity'] in environments else ({'performer','thinker','described'}|({'conscious','feeler'} if archive.get('semantic_contract')=='semantic-ranges-v23' else set()))):raise ValueError('subject relation')
      if s['entity'] in environments and s['entity']!=sc['scene']+':environment':raise ValueError('environment scene')
      subject_ids.add(s['entity'])
     for k,allowed in [('forms',{'speech','action','thought','narration','uncertain'}),('about_time',{'current','past','future','hypothetical','unknown'})]:
      if k=='forms' and extended:allowed=allowed|{'feel'}
      if not m[k] or set(m[k])-allowed:raise ValueError(k)
     if not isinstance(m['content'],str) or not m['content'].strip():raise ValueError('content')
     observers=set();key=f"{sc['scene']}:r{len(scopes)+1:03d}"
     for g in m['got_by']:
      if set(g)!={'observer','modes'} or g['observer'] not in ids or g['observer'] in observers or not g['modes'] or set(g['modes'])-({'visual','auditory','bodily','reading','internal','inferred','unspecified'}|({'feel'} if extended else set())):raise ValueError('acquisition')
      observers.add(g['observer']);edges.append(dict(deepcopy(g),contents=[key]))
     scopes.append(dict(id=key,episode=eid,actor=next(iter(subject_ids)) if len(subject_ids)==1 else None,subjects=deepcopy(m['subjects']),forms=m['forms'],about_time=m['about_time'],content=m['content'],source_refs=deepcopy(refs),acquisitions=deepcopy(m['got_by']),links=[],acquisition_status='model_proposed',evidence_scope='context_not_delivered_content'))
     keys.append(key);group.append(key)
    groups.append(group)
   episodes.append(dict(id=eid,contents=keys,source_groups=groups,access=edges))
  scenes.append(dict(id=sc['scene'],scopes=scopes,episodes=episodes))
 return dict(schema='second-pass-information-v8',scenes=scenes,personal_memory=False,parent_digest=digest(archive))
