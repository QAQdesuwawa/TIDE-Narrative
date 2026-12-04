"""Whole input chapter scope and deterministic evidence aliases."""
from copy import deepcopy
from .second_pass_delivery_units import SYSTEM as BASE,accept as accept_units,project_interactions

SYSTEM=BASE.replace('你是故事外的案件分析员，完成第二轮。','你是故事外的案件分析员，完成当前整章材料的第二轮。输入scenes列表共同组成这次处理范围；依次处理列表中所有场景及其中阶段，输出该章的完整整理结果。一个【交互】完成后继续下一段交互，直到覆盖末尾场景的后续事情，再写唯一的【完成】。重要内容按信息差组织，附带描写可以合写；完整处理范围不等于每句都独立一条。').replace('字段ID裸写，正文人物用{{ID}}。','来源可直接使用输入passage ID，或已列出的环境材料ID；后者由本地按该材料的units回指原文。phase编号和environment_subject是时间/对象定位，不作为原文来源。字段ID裸写，正文人物用{{ID}}。')

def normalize_sources(archive,text):
 units={u['id'] for u in archive['units']};aliases={}
 for scene in archive['scenes']:
  for phase in scene.get('phases',[]):
   for env in phase.get('environment',[]):
    key=env['id'];refs=env['units']
    if key in units or key in aliases or not refs or not set(refs)<=set(scene['units']):raise ValueError('invalid evidence alias')
    aliases[key]=list(refs)
 lines=[];log=[]
 for line in text.splitlines():
  if line.startswith('来源：'):
   original=[s.strip() for s in line[3:].split(',')];refs=[]
   for token in original:
    if token in units:refs.append(token)
    elif token in aliases:refs.extend(aliases[token])
    else:raise ValueError('unknown evidence source: '+token)
   refs=list(dict.fromkeys(refs));line='来源：'+','.join(refs)
   if original!=refs:log.append(dict(original=original,resolved=refs))
  lines.append(line)
 return '\n'.join(lines),log

def accept(archive,text):
 normalized,log=normalize_sources(archive,text)
 r=accept_units(archive,normalized)
 r['source_alias_resolutions']=log
 coverage=[]
 for scene in r['scenes']:
  cited={ref['source'] for s in scene['scopes'] for ref in s['source_refs']}
  expected=next(x for x in archive['scenes'] if x['id']==scene['id'])
  coverage.append(dict(scene=scene['id'],unreferenced_phases=[ph['id'] for ph in expected.get('phases',[]) if not cited.intersection(ph['units'])],unreferenced_units=[u for u in expected['units'] if u not in cited]))
 r['coverage']=coverage
 r['scope_status']='needs_review' if any(x['unreferenced_phases'] for x in coverage) else 'structurally_covered'
 r['schema']='chapter-delivery-v25'
 return r
