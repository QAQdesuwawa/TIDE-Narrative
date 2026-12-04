"""Multi-subject second-pass contract, independent from legacy single-actor validators."""
from copy import deepcopy
from .second_pass_compact import prepare
from .pipeline import digest
from .second_pass_expansion import SYSTEM as PREVIOUS
SYSTEM=PREVIOUS.replace('归属待定可actor=null','归属待定可subjects=[]').replace('具体思想是否归于某角色由上下文判断','具体思想是否归于某角色由上下文判断').replace('actor明确实际言行思想主体，自身经历也列该角色self。','subjects列出本项涉及的主体及其关系，自身经历也列该角色self。').replace('"actor":"实体id或null"','"subjects":[{"entity":"实体id","roles":["performer/thinker/experiencer/described中的适用项"]}]')
SYSTEM += '''
主体关系：performer是做动作或说话者，thinker是具体思想或推论的持有者，experiencer是直接经历该变化者，described是背景描述涉及的人物。一个内容可以有多个主体，每人可以有多个关系。self对应performer、thinker或experiencer中的该角色，described说明被描述的对象。got_by仍独立记录谁取得这一项完整内容。
例如“甲乙一起走出房间”，subjects可分别列甲乙的performer/experiencer，甲乙都以self取得，丙若目睹则以seen取得。作者说明“甲从小住在海边”，甲是described，获取关系按正文实际依据；角色甲的具体担忧则甲是thinker并self取得。共同动作可以保留一项；具体思想按各自归属保留。辅助姿态和普通语气随对应言行一起记录，语义有区别的具体思想和背景才需要各自材料。
'''

def accept(archive,data):
 if data.get('type')=='json_object':data={k:v for k,v in data.items() if k!='type'}
 if set(data)!={'scenes'}:raise ValueError('envelope')
 ids={e['id'] for e in archive['entities']};original={s['id']:s for s in archive['scenes']};units={u['id']:u for u in archive['units']}
 if len(data['scenes'])!=len(original) or {s['scene'] for s in data['scenes']}!=set(original):raise ValueError('scene coverage')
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
     subject_ids=set();self_ids=set()
     for s in m['subjects']:
      if set(s)!={'entity','roles'} or s['entity'] not in ids or s['entity'] in subject_ids or not s['roles'] or set(s['roles'])-{'performer','thinker','experiencer','described'}:raise ValueError('subject relation')
      subject_ids.add(s['entity'])
      if set(s['roles'])&{'performer','thinker','experiencer'}:self_ids.add(s['entity'])
     for k,allowed in [('forms',{'speech','action','thought','narration','uncertain'}),('about_time',{'current','past','future','hypothetical','unknown'})]:
      if not m[k] or set(m[k])-allowed:raise ValueError(k)
     if not isinstance(m['content'],str) or not m['content'].strip():raise ValueError('content')
     observers=set();key=f"{sc['scene']}:r{len(scopes)+1:03d}"
     for g in m['got_by']:
      if set(g)!={'observer','modes'} or g['observer'] not in ids or g['observer'] in observers or not g['modes'] or set(g['modes'])-{'self','heard','seen','understood'}:raise ValueError('acquisition')
      if 'self' in g['modes'] and g['observer'] not in self_ids:raise ValueError('self subject relation')
      observers.add(g['observer']);edges.append(dict(deepcopy(g),contents=[key]))
     scopes.append(dict(id=key,episode=eid,actor=next(iter(subject_ids)) if len(subject_ids)==1 else None,subjects=deepcopy(m['subjects']),forms=m['forms'],about_time=m['about_time'],content=m['content'],source_refs=deepcopy(refs),acquisitions=deepcopy(m['got_by']),links=[],acquisition_status='model_proposed',evidence_scope='context_not_delivered_content'))
     keys.append(key);group.append(key)
    groups.append(group)
   episodes.append(dict(id=eid,contents=keys,source_groups=groups,access=edges))
  scenes.append(dict(id=sc['scene'],scopes=scopes,episodes=episodes))
 return dict(schema='second-pass-multi-subject-v7',scenes=scenes,personal_memory=False,parent_digest=digest(archive))
