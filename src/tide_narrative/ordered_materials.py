"""R42 model-visible ordered text; stable identities remain local."""
from copy import deepcopy
from .quote_locator import locate, locate_head_tail, locate_compatible

from .ordered_prompt_r71 import SYSTEM


def build(archive):
 from .mounted_materials import build_legacy
 wire,local=build_legacy(archive)
 labels={};used=set()
 def label(name,identity):
  base=name.replace(' ','·');v=base;n=2
  while v in used:v=f'{base}（对象{n}）';n+=1
  used.add(v);labels[v]=identity;return v
 subjects=[]
 for e in archive['entities']:
  subjects.append({'称呼':label(e['names'][0],e['id']),'系统别名':deepcopy(e['names'])})
 scenes=[]
 all_phase_labels={p['id']:f'场景{i+1}/阶段{j+1}' for i,s in enumerate(wire['scenes']) for j,p in enumerate(s['timeline'])}
 for i,s in enumerate(wire['scenes']):
  env=label(f'场景环境{i+1}',s['id']+':environment')
  phases={p['id']:p for p in s['timeline']};texts=[]
  phase_labels={p['id']:f'阶段{j+1}' for j,p in enumerate(s['timeline'])}
  navigation=[{'阶段':phase_labels[p['id']],'位置':p['placement'],'与前阶段关系':p['relation_to_previous'],'参照阶段':phase_labels.get(p['previous'],all_phase_labels.get(p['previous']))} for p in s['timeline']]
  for p in s['passages']:
   notes=[];world_marked=False
   for m in p['marks']:
    if m['kind']=='phase':
     ph=phases[m['id']];notes.append({'类型':'时间','阶段':phase_labels[m['id']],'位置':ph['placement'],'与前阶段关系':ph['relation_to_previous']})
    elif m['kind']=='world_reference':
     if not world_marked:notes.append({'类型':'world_reference','材料主体':'world','状态':'相关系统材料已在本地保存；角色关系按本块原文判断'});world_marked=True
    else:
     note={'类型':m['kind'],'内容':m['content']}
     if 'environment_subject' in m:note['主体']=env
     if 'world_subject' in m:note['材料主体']='world';note['用途']='世界材料参考，角色取得另判'
     for k in ('placement','relation_to_scene','time_context'):
      if k in m:note[k]=m[k]
     notes.append(note)
   texts.append({'有界原文':'【材料开始】\n'+p['text']+'\n【材料结束】','已有参考说明':notes})
  scenes.append({'环境主体':env,'阶段导航':navigation,'连续材料':texts})
 local['relation_transport']='r62'
 local['model_protocol']='ordered-text-r42';local['model_subject_bindings']=labels
 local['quote_encoding']='head-tail-v1'
 local['attachment_scope']='sentence-r52'
 local['core_reference_protocol']='r53'
 alias_ids={}
 for e in archive['entities']:
  for name in e['names']:alias_ids.setdefault(name,set()).add(e['id'])
 for name,ids in alias_ids.items():
  if len(ids)==1 and (name not in labels or labels[name] in ids):labels[name]=next(iter(ids))
 return {'处理状态':{'第一轮':'系统原文、时间、环境和背景已保存','本轮任务':'判定角色归属及实际取得范围；已有说明不是已完成的角色关系'},'主体称呼':subjects,'有序场景':scenes},local

def reduce_output(archive,text):
 """Bind unique literal anchors and visible handles; never infer knowledge."""
 bindings=archive['model_subject_bindings'];out=[];audit=[];issues=[]
 locator=locate_compatible if archive.get('quote_encoding')=='head-tail-v1' else locate
 active_source=None
 def subject(name,n,raw):
  if name in bindings:return bindings[name]
  from .collective_subjects import preserve_group
  identity=preserve_group(archive,name,active_source,n,raw)
  if identity:audit.append({'line':n,'kind':'collective_expression','name':name,'entity':identity,'members':'unestablished'})
  return identity or name
 lines=text.splitlines()
 for n,raw in enumerate(lines,1):
  line=raw.strip()
  if line in {'【材料】','【环境】','【交互】'}:active_source=None
  if line=='【环境】':
   out.append('【材料】');audit.append({'line':n,'kind':'material_marker','original':line,'normalized':'【材料】'});continue
  key,sep,value=line.partition('：')
  if not sep:key,sep,value=line.partition(':')
  if key=='定位' and sep:
   context=None
   for following in lines[n:]:
    if following.strip().startswith('【'):break
    k,sp,v=following.strip().partition('：')
    if not sp:k,sp,v=following.strip().partition(':')
    if k=='前文' and sp:context=v.strip();break
   hits=[];ambiguous=False;scope_status=None
   for i,u in enumerate(archive['units']):
    if u.get('temporary_scope'):continue
    located=locator(u['text'],value.strip())
    if located['status']=='ambiguous':ambiguous=True
    if located['status']!='located':continue
    if context is not None and (i==0 or locator(archive['units'][i-1]['text'],context)['status']!='located'):continue
    hits.append(u['id'])
   if not hits and not ambiguous:
    from .continuous_sources import build_scope
    scope,scope_status=build_scope(archive,value.strip(),locator,context)
    if scope is not None:
     if not any(u['id']==scope['id'] for u in archive['units']):archive['units'].append(scope)
     hits.append(scope['id']);audit.append({'line':n,'kind':'continuous_source_scope','anchor':value.strip(),'scope':scope})
   if len(hits)==1 and not ambiguous:
    from .continuous_sources import extend_scope
    quotes=[]
    for following in lines[n:]:
     if following.strip().startswith('【'):break
     k,sp,v=following.strip().partition('：')
     if not sp:k,sp,v=following.strip().partition(':')
     if k=='核心' and sp:quotes.append(v.strip())
    extended,evidence=extend_scope(archive,hits[0],quotes,locator)
    if extended is not None:
     if not any(u['id']==extended['id'] for u in archive['units']):archive['units'].append(extended)
     audit.append({'line':n,'kind':'scope_extended_by_cores','previous':hits[0],'scope':extended,'evidence':evidence});hits=[extended['id']]
    active_source=hits[0]
    out.append('来源：'+hits[0]);audit.append({'line':n,'anchor':value.strip(),'source':hits[0]})
   else:
    out.append('来源：__unbound__');issues.append({'line':n,'reason':'anchor_ambiguous' if hits or ambiguous or scope_status=='ambiguous' else 'anchor_unlocated','anchor':value.strip()})
  elif key=='前文' and sep:continue
  elif key in {'归属','获取'} and sep:
   left,bar,quote=value.partition('｜')
   if not bar:left,bar,quote=value.partition('|')
   if archive.get('relation_transport')=='r62' and key=='获取' and bar:
    import re
    if any(c in left for c in '（）()'):
     issues.append({'line':n,'reason':'acquisition_scope_qualified','original':raw});continue
    groups=re.split('[；;]',left.strip())
    if len(groups)>1:
     pairs=[g.strip().split(maxsplit=1) for g in groups]
     if all(len(p)==2 and p[0] in bindings for p in pairs):
      out.extend(key+'：'+subject(p[0],n,raw)+' '+p[1]+'｜'+quote for p in pairs)
      audit.append({'line':n,'kind':'expand_shared_acquisition','original':raw,'count':len(pairs)});continue
     issues.append({'line':n,'reason':'acquisition_group_unbound','original':raw});continue
   pair=left.strip().split(maxsplit=1)
   if len(pair)==2 and bar:
    # Explicit known names sharing labels and one scope: normalize locally.
    # An already-bound collective surface keeps its own identity.
    if pair[0] not in bindings:
     import re
     names=re.split('[、，,]',pair[0])
     if len(names)>1:
      if all(name in bindings for name in names):
       identities=list(dict.fromkeys(bindings[name] for name in names))
       out.extend(key+'：'+identity+' '+pair[1]+'｜'+quote for identity in identities)
       audit.append({'line':n,'kind':'expand_shared_subjects','original':raw,'names':names,'entities':identities,'labels':pair[1],'quote':quote});continue
      issues.append({'line':n,'reason':'shared_subject_unbound','original':raw,'names':names});continue
    out.append(key+'：'+subject(pair[0],n,raw)+' '+pair[1]+'｜'+quote)
   else:out.append(raw)
  else:out.append(raw)
 return '\n'.join(out),audit,issues
