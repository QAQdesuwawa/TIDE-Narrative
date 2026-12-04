"""R42 model-visible ordered text; stable identities remain local."""
from copy import deepcopy
from .quote_locator import locate, locate_head_tail

SYSTEM = """你是故事外的案件分析员，完成第二轮人物和信息范围标注。输入是按场景与已有阶段顺序排列的本章连续原文及第一轮说明。时间说明区分当前、过去、同时和未知；排列次序不自动证明因果。第一轮环境、背景记录已经保存，直接结合正文理解。
任务重点是重要交互、具体思想和信息差：谁做了什么、说了什么、心里有什么，哪些角色实际取得哪部分。先读上下文再标关系。每份原文用【材料开始】与【材料结束】界定，其后的已有说明是参考。跨块阅读用于理解；每条定位和内容选区取自同一个块的原文。跨块的一次交互分别开【材料】标注，仍放同一【交互】中，本地沿原文次序装配。边界不要求逐块填写，同块可以有多条关系。取得者和范围相同的连续言行与附带语气可以合写；私人理由和公开说法的范围不同则分别选取。同一人物可有多条关系，同一原文可支持多个人。
归属与获取各自成立，可以只写其中一类。看到一个环境变化时写获取就完成该关系，本地已保留环境本身；已有记录不需要为配齐字段重写。归属mental表示该人的思想、推论、感受或明确自身意识，具体差异由原文保留；重要的是主体与范围，细分thinker/feeler/conscious也兼容。mental内容本地只交给所属主体，无需再填自身获取。performer表示实际言行，described表示被介绍的背景，environment表示环境记录；这三类归属本身不自动产生人物知情。说话是公开说法，不自动证实其内容。
获取方式为visual/auditory/internal/reading/inferred/feel/bodily/unspecified。获取行选中的原文就是该人物得到的内容；旁人的私人思想与叙述者背景，按原文支持的范围分别处理。系统知道的身份不代表角色知道真名，原话中的称呼照原文保留。群体所知留在群体，不能据此认定具体成员知道。
只输出新增明确关系；其余原文与已有记录本地照常保存，不需要空材料块或逐段列清单。处理整个输入后写【完成】，不是只处理示例或开头。
格式：
【交互】
【材料】
定位：当前原文段中足以定位的一段原样文字
归属：主体称呼 mental｜该主体的原文内容范围
获取：主体称呼 auditory｜此人实际听到的原文内容范围
【完成】
定位只绑定来源，不表示整段交付。原文片段重复时，可在同一材料另写“前文：紧邻前一段的原样文字”辅助本地定位。原文跨段时在同一交互中再开材料；不同关系可以选择同段不同范围。引用使用首尾缩写：选好当前块内一个连续内容范围，只写其前三字符…后三字符，本地恢复包括中间的完整原文；六字符以内原样保留，也可直接写完整片段。定位和关系范围均可用这个格式。首尾遇到重复可多写几个字符，或用前文辅助定位。重要解释的条件与核心含义留全；不同取得范围分别写关系行，每条缩写的中间内容都会交给该行人物。主体使用输入称呼。原文出现新人物或群体时，就近写“主体：新甲 individual｜原文称谓”或“主体：新乙 group｜原文群体称谓”，后续复用新甲/新乙，本地生成编号。
例：人物林岚、陈越。输入原文：
【材料开始】
林岚担心账本暴露，趁陈越背对她把账本藏进抽屉。
【材料结束】
【材料开始】
林岚笑着说：账本烧了。陈越回答：那就好。
【材料结束】
【交互】
【材料】
定位：林岚担心账本暴露
归属：林岚 mental｜林岚担心账本暴露
归属：林岚 performer｜趁陈越背对她把账本藏进抽屉。
【材料】
定位：林岚笑着说：账本烧了。
归属：林岚 performer｜林岚笑着说：账本烧了。
获取：陈越 visual,auditory｜林岚笑着说：账本烧了。
归属：陈越 performer｜陈越回答：那就好。
获取：林岚 auditory｜陈越回答：那就好。
【完成】
首尾缩写例：上面“林岚笑着说：账本烧了。”可以写成“林岚笑…烧了。”，本地恢复这整句话。私人思想单独选范围，公开台词另选范围。林岚的私人担心归她，陈越只得到公开说法。另如原文“陈越看见灯熄灭”，已有环境记录时，只写定位及“获取：陈越 visual｜灯熄灭”即可，不要求配一条归属。
"""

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
 for i,s in enumerate(wire['scenes']):
  env=label(f'场景环境{i+1}',s['id']+':environment')
  phases={p['id']:p for p in s['timeline']};texts=[]
  for p in s['passages']:
   notes=[]
   for m in p['marks']:
    if m['kind']=='phase':
     ph=phases[m['id']];notes.append({'类型':'时间','位置':ph['placement'],'与前阶段关系':ph['relation_to_previous']})
    else:
     note={'类型':m['kind'],'内容':m['content']}
     if 'environment_subject' in m:note['主体']=env
     for k in ('placement','relation_to_scene'):
      if k in m:note[k]=m[k]
     notes.append(note)
   texts.append({'有界原文':'【材料开始】\n'+p['text']+'\n【材料结束】','已有参考说明':notes})
  scenes.append({'环境主体':env,'连续材料':texts})
 local['model_protocol']='ordered-text-r42';local['model_subject_bindings']=labels
 local['quote_encoding']='head-tail-v1'
 return {'主体称呼':subjects,'有序场景':scenes},local

def reduce_output(archive,text):
 """Bind unique literal anchors and visible handles; never infer knowledge."""
 bindings=archive['model_subject_bindings'];out=[];audit=[];issues=[]
 locator=locate_head_tail if archive.get('quote_encoding')=='head-tail-v1' else locate
 lines=text.splitlines()
 for n,raw in enumerate(lines,1):
  line=raw.strip();key,sep,value=line.partition('：')
  if not sep:key,sep,value=line.partition(':')
  if key=='定位' and sep:
   context=None
   for following in lines[n:]:
    if following.strip().startswith('【'):break
    k,sp,v=following.strip().partition('：')
    if not sp:k,sp,v=following.strip().partition(':')
    if k=='前文' and sp:context=v.strip();break
   hits=[]
   for i,u in enumerate(archive['units']):
    if locator(u['text'],value.strip())['status']!='located':continue
    if context is not None and (i==0 or locator(archive['units'][i-1]['text'],context)['status']!='located'):continue
    hits.append(u['id'])
   if len(hits)==1:
    out.append('来源：'+hits[0]);audit.append({'line':n,'anchor':value.strip(),'source':hits[0]})
   else:
    out.append('来源：__unbound__');issues.append({'line':n,'reason':'anchor_ambiguous' if hits else 'anchor_unlocated','anchor':value.strip()})
  elif key=='前文' and sep:continue
  elif key in {'归属','获取'} and sep:
   left,bar,quote=value.partition('｜')
   if not bar:left,bar,quote=value.partition('|')
   pair=left.strip().split(maxsplit=1)
   if len(pair)==2 and bar:
    out.append(key+'：'+bindings.get(pair[0],pair[0])+' '+pair[1]+'｜'+quote)
   else:out.append(raw)
  else:out.append(raw)
 return '\n'.join(out),audit,issues
