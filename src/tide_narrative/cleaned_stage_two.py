"""Second-stage cleaned-text view with explicit, coarse original provenance."""
from copy import deepcopy
from .semantic_prompt_role_source import SYSTEM as LEGACY_SYSTEM, PROTOCOL, PROMPT_REVISION
from .role_source_wire import accept as accept_roles
from .semantic_materials_r74 import identity

SYSTEM = LEGACY_SYSTEM.replace('原文', '清洗材料').replace(
 '清洗材料是事实原料；第一轮的阶段经过、时间、environment和world是已整理结果，直接沿用；',
 '输入是第一轮清洗后的连续过程材料及已有时间标记，作为本轮语义原料；独立系统背景与原始全文由本地保存；')

def build(archive):
 local=deepcopy(archive)
 local['original_archive']=deepcopy(archive)
 local['units']=[];local['scenes']=[];mapping={};scenes=[]
 for s in archive['scenes']:
  phases=[];units=[];rows=[]
  for p in s['phases']:
   uid=identity('cleaned', [s['id'],p['id'],p['account']])
   local['units'].append(dict(id=uid,text=p['account']))
   units.append(uid)
   ph=deepcopy(p);ph['units']=[uid];ph['environment']=[];phases.append(ph)
   mapping[uid]=dict(scene=s['id'],phase=p['id'],original_units=deepcopy(p['units']),precision='source-unit',semantic_delivery=False)
   rows.append(dict(材料=p['account'],时间位置=p['placement'],与前过程关系=p['relation_to_previous']))
  scene=deepcopy(s);scene.update(units=units,phases=phases,time_notes=[])
  local['scenes'].append(scene)
  scenes.append({'连续过程':rows})
 local['world']=[]
 local['model_protocol']=PROTOCOL
 local['cleaned_source_map']=mapping
 local['source_representation']='first-stage-cleaned-v1'
 local['output_semantics']='role-meaning-local-referents-v2'
 local['prompt_revision']=PROMPT_REVISION
 # Provenance from raw units must not be misread as cleaned offsets.
 local.pop('source_transport',None)
 wire={'本轮材料':'第一轮已清洗的连续过程；按角色整理，引用选取以下清洗材料。','场景':scenes}
 return wire,local

def accept(local,text):
 result=accept_roles(local,text)
 mapping=local['cleaned_source_map']
 for interaction in result['interactions']:
  for role in interaction['roles']:
   for entry in role['entries']:
    for field in ('selections','references'):
     for selection in entry[field]:
      selection['source_representation']='first-stage-cleaned-v1'
      selection['original_provenance']=[dict(cleaned_source=r['source'],**deepcopy(mapping[r['source']])) for r in selection['source_refs']]
 result['receipt']['original_binding']='source-unit provenance only; cleaned offsets are not original offsets'
 return result
