"""Semantic ranges: delivery independent of form labels and presentation."""
from copy import deepcopy
from .second_pass_flat_text import parse as parse_flat, reduce_records
from .second_pass_dossier_reading import normalize_relations
from .second_pass_environment import prepare as prepare_env,project

SYSTEM="""你是故事外的案件分析员，完成第二轮：在已有场景和时间组织上，保留重要交互，明确不同角色实际取得的内容。原文、场景、阶段、环境已由第一轮提供；你负责语义范围，本地负责来源、编号、关系表及时间关联。
好的结果是：提议、回应、条件、决定及重要变化连贯，人物自己的具体思想和感受保住，旁人取得符合原文的信息。重要性决定详略，性质标签只是描述，不改变交付。同一获取范围的连续动作语气可以合写；范围不同的内容就近分块，仍同属完整交互。每块表示其中列出的自身归属者和接收者能取得的全部内容。
主体关系：thinker持有本块具体思想；feeler直接体验本块感受；conscious有意识实施本块言行。这三种明确自身范围，本地直接保存给对应人物，不再重复填写自己获取。performer仅确认实施（不据此确认意识）；described是被描述对象；environment是输入environment_subject对应的环境。正文混有旁白或隐藏结果时，将自身范围与这些内容就近区分。环境不作为获取者。
获取只写额外取得者及途径，可多行：visual、auditory、feel、reading、inferred、unspecified。feel是粗粒度直接感受，无需继续细分五感。具体想法可用thought，感受可用feel，多标签并存不会改变归属。明确取得但途径未细说可用unspecified；未建立额外取得填无。
文保存主要内容；附文保存相关粗粒度描述。两者都按本块归属和获取范围交付，附文不是特殊权限。作者背景没有获知依据时，described且获取无即可保存在系统。语气可直接随发言；附带内容取得范围不同时，另一个续段块保存，仍在同一交互内。标签分类模糊不妨碍完成。
时间：第一轮phases描述发生位置及关系，原文顺序只是阅读顺序；当前发言谈到未来不把发言移到未来。默认复用来源关联的阶段，时间行只补内容指向past/future/hypothetical/unknown等，有多种含义就在文中说明各自对象。省略时间表示继承阶段；来源跨阶段时本地保留多重关联，不猜具体时点。环境变化和其前后活动沿既有关系保留。时间相邻不是因果。
输出平铺文本，第一块或新完整交互用【新段】，同一交互内部用【续段】。每块按来源、主体、性质、可选时间、获取、文或附文顺序。主体/获取可多行；多人无需抄多份正文。来源填已有passage ID，字段ID用裸ID，正文人物用{{ID}}。性质speech/action/thought/feel/narration/uncertain可多选。全部结束【完成】。内容未明确的部分如实保留不确定性；获取无不表示角色不知道。
示例：a、b在屋里。a担心来历暴露，笑着说“明天再谈”。随后灯灭了，a感到压迫，决定先离开。场景s1，来源u1/u2/u3：
【新段】
来源：u1
主体：a thinker
性质：thought,feel
获取：无
文：{{a}}担心自己的来历暴露。
【续段】
来源：u1
主体：a conscious
性质：speech,action
时间：future
获取：b visual,auditory
文：{{a}}笑着说：“明天再谈。”
【续段】
来源：u2
主体：s1:environment environment
性质：narration
获取：无
文：随后屋里的灯熄灭了。
【续段】
来源：u3
主体：a feeler,thinker
性质：feel,thought
获取：无
文：{{a}}感到压迫，决定先离开。
【完成】
例中环境变化原文未明确谁取得，仍保留系统材料；a的私人内容不交给b。当前发言与未来安排分别保留，决定离开不是已离开。若原文另写a略感疲倦，可用a feeler、性质feel、获取无和附文保存，a仍取得该感受。上述是语义示例，实际人物、来源和环境ID使用输入值。
"""

def prepare(archive,packet):
 a,p=prepare_env(archive,packet);a['semantic_contract']='semantic-ranges-v23'
 from .second_pass_reader import compact_reader
 p=compact_reader(p)
 # Keep references, remove repeated raw source payloads already in passages.
 for scene in p['scenes']:
  for ph in scene.get('phases',[]):
   for env in ph.get('environment',[]):env.pop('source_units',None)
 return a,p

def accept(archive,text):
 if archive.get('semantic_contract')!='semantic-ranges-v23':raise ValueError('contract')
 lines=[];ancillary=[];has_time=False;active=False;kind=False
 for raw in text.splitlines():
  line=raw.strip()
  if line in ('【新段】','【续段】'):
   if active:ancillary.append(kind)
   active=True;has_time=False;kind=False
  if line.startswith('时间：'):has_time=True
  if line.startswith('获取：') and not has_time:
   lines.append('时间：unknown');has_time=True
  if line.startswith('附文：'):raw='文：'+line[3:];kind=True
  if line=='【完成】' and active:ancillary.append(kind);active=False
  lines.append(raw)
 # Reuse multiline relation parsing, with no v20 annotation or pending semantics.
 from .second_pass_completion import parse
 rows,changes=normalize_relations(parse('\n'.join(lines)))
 result=reduce_records(archive,rows)
 for scene in result['scenes']:
  original=next(s for s in archive['scenes'] if s['id']==scene['id'])
  scene['phases']=deepcopy(original.get('phases',[]));scene['environment_subject']=scene['id']+':environment'
 scopes=[s for scene in result['scenes'] for s in scene['scopes']]
 for scope,row,attached in zip(scopes,rows,ancillary):
  scope['presentation']='attached' if attached else 'main'
  scope['time_interpretation']='content_time_with_inherited_occurrence'
  for sub in scope['subjects']:
   if set(sub['roles']) & {'thinker','feeler','conscious'}:
    if not any(e['observer']==sub['entity'] for e in scope['acquisitions']):
     scope['acquisitions'].append(dict(observer=sub['entity'],modes=['internal']))
    scope.setdefault('own_content_basis',[]).append(deepcopy(sub))
 for scene in result['scenes']:
  byid={s['id']:s for s in scene['scopes']}
  for scope in scene['scopes']:
   sources={r['source'] for r in scope['source_refs']}
   scope['phase_refs']=[ph['id'] for ph in scene['phases'] if sources.intersection(ph['units'])]
  for ep in scene['episodes']:
   ep['access']=[dict(deepcopy(e),contents=[key]) for key in ep['contents'] for e in byid[key]['acquisitions']]
 result['schema']='semantic-ranges-v23';result['local_relation_normalizations']=changes
 return result
