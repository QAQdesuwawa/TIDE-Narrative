"""Explicit interaction container; no parent-level delivery permissions."""
from copy import deepcopy
from .second_pass_ranges import accept as accept_ranges,prepare as prepare_ranges

SYSTEM="""你是故事外的案件分析员，完成第二轮。依据连续原文和第一轮阶段，保留重要交互、人物具体思想与感受、环境变化，以及各角色实际取得的信息。
输出有两个层次：
【交互】是一次完整交互的容器，装若干【内容】，自身没有主体、获取或正文。
【内容】是这次交互里的一份具体内容，它自己的主体和获取只指它自己的文/附文。人物思想、公开提议和另一人回答可以同一交互，分别放进三个内容。每份关系就近填写，模型不编ID、不数下标，本地生成引用并按容器组装角色材料。
质量看重要交互和信息差是否保住，不看拆了多少条。相同取得范围的连续动作语气可合写；不同人取得不同部分时，在同一交互内分为可各自引用的内容。内容的原文来源可以重叠。
主体：人物ID thinker（持有本内容的思想）、feeler（体验本内容感受）、conscious（有意识实施本内容言行），本地复用该人物自身取得；performer仅确认实施，described仅确认被描述；环境用输入environment_subject和environment。多人共同具有同一内容时可多行，各自不同的言行在各自内容中填写。
获取：额外角色ID 途径，可多行。途径visual/auditory/feel/reading/inferred/unspecified只说明如何取得当前内容，实际交付的是这份正文，不会根据途径自动挑选其中子句。无额外取得者填无。未建立获取不表示角色不知道。feel可粗保留难分类感受；原文明确的取得关系依上下文判断。
性质：speech/action/thought/feel/narration/uncertain可多选，仅描述内容，不决定权限。文为核心，附文为相关粗描述；两者按本内容范围交付。旁白无获知依据可described和获取无保存在系统。附带思索未给具体思想时随表达保留，不补想法。
时间：发生位置复用第一轮phases，来源顺序只是阅读位置。可选时间行仅写past/future/hypothetical/unknown等内容指向标签，解释放正文。当前说未来计划不等于计划已发生。环境变化及前后活动沿阶段关系保留；本地恢复来源关联，不推断新因果。
每份内容按来源、主体、性质、可选时间、获取、文或附文排列。多人逐行写，多个标签逗号连接。字段ID裸写，正文人物用{{ID}}。全部完成写【完成】。
示例阅读说明（以下说明用于理解，不属于返回内容）：a担心暴露藏身处，向b和c提议改日碰面。b回答同意。随后室内熄灯，a感到压迫。来源u1,u2,u3，环境s1:environment。本地会让a取得自己的担心、提议、感受及b的回答，让b和c取得相应公开内容。所有内容同属一个交互，但各自取得范围不同。实际以输入原文判断。
下面是完整返回格式示例，从【交互】开始，到【完成】结束：
【交互】
【内容】
来源：u1
主体：a thinker
性质：thought
获取：无
文：{{a}}担心暴露自己的藏身处。
【内容】
来源：u1
主体：a conscious
性质：speech
时间：future
获取：b auditory
获取：c auditory
文：{{a}}向{{b}}和{{c}}提议改日碰面。
【内容】
来源：u2
主体：b conscious
性质：speech
获取：a auditory
获取：c auditory
文：{{b}}回答：“好，就这样定。”
【内容】
来源：u3
主体：s1:environment environment
性质：narration
获取：无
文：随后室内灯光熄灭。
【内容】
来源：u3
主体：a feeler
性质：feel
获取：无
文：{{a}}感到一阵难以言明的压迫。
【完成】

"""

def prepare(archive,packet):
 a,p=prepare_ranges(archive,packet)
 a['delivery_contract']='interaction-content-v24'
 return a,p

def accept(archive,text):
 if archive.get('delivery_contract')!='interaction-content-v24':raise ValueError('delivery contract')
 owners={u:s['id'] for s in archive['scenes'] for u in s['units']}
 groups=[];records=[];current=None;group=None;finished=False
 def close():
  nonlocal current
  if current is not None:
   if not current:raise ValueError('empty content')
   records.append(current);groups.append(group);current=None
 for raw in text.splitlines():
  line=raw.strip()
  if not line:continue
  if finished:raise ValueError('trailing content')
  if line=='【交互】':
   close();group=0 if group is None else group+1
  elif line=='【内容】':
   if group is None:raise ValueError('content without interaction')
   close();current=[]
  elif line=='【完成】':close();finished=True
  else:
   if current is None:raise ValueError('interaction has no delivery fields')
   current.append(raw)
 if not finished or not records:raise ValueError('incomplete response')
 lines=[];previous=None
 for g,rec in zip(groups,records):
  source=next((v.split('：',1)[1] for v in rec if v.startswith('来源：')),None)
  if source is None:raise ValueError('content source')
  scenes={owners.get(u.strip()) for u in source.split(',')}
  if None in scenes or len(scenes)!=1:raise ValueError('ambiguous content scene')
  key=(g,next(iter(scenes)))
  lines.append('【新段】' if key!=previous else '【续段】');lines.extend(rec);previous=key
 lines.append('【完成】')
 result=accept_ranges(archive,'\n'.join(lines))
 scopes=[s for scene in result['scenes'] for s in scene['scopes']]
 if len(scopes)!=len(groups):raise ValueError('content binding')
 result['interactions']=[]
 for i in sorted(set(groups)):
  key=f'interaction:{i+1:04d}';members=[]
  for scope,g in zip(scopes,groups):
   if g==i:scope['interaction']=key;members.append(scope['id'])
  result['interactions'].append(dict(id=key,contents=members))
 result['schema']='interaction-content-v24'
 return result

def project_interactions(result,observer):
 scopes={s['id']:s for sc in result['scenes'] for s in sc['scopes']}
 out=[]
 for group in result['interactions']:
  chosen=[]
  for key in group['contents']:
   s=scopes[key];edges=[e for e in s['acquisitions'] if e['observer']==observer]
   if edges:chosen.append(dict(id=key,content=s['content'],modes=list(dict.fromkeys(m for e in edges for m in e['modes'])),phase_refs=deepcopy(s['phase_refs'])))
  if chosen:out.append(dict(interaction=group['id'],contents=chosen))
 return out
