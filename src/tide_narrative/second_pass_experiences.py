"""Whole experiences contain independently attributable contents; one second-pass call."""
from copy import deepcopy
from .second_pass_compact import prepare, accept as accept_flat

SYSTEM_V2_ARCHIVED = '''你是故事外的案件分析员，完成第二轮人物经历整理，不扮演任何人物。第一轮已经整理场景与时间，本轮沿连续正文还原谁做、谁说、谁具体想了什么，以及谁实际获得了其中哪些内容。
输入entities是系统人物索引，姓名不表示其他角色知道其真名。scenes.passages是连续材料，短id供回指；context和time_notes辅助定位，正文是依据。
组织分两层：episode装一段仍在继续的交互，contents按这段交互的实际先后装内容。episode本身没有统一正文或听众。每份content只包含可一起归属和交付的内容，分别标主体、表达、时间和获得者。公开发言及随附动作语气通常一起保留；具体未说出的思想单独放一份content，仍在同一episode内。不是逐词切分，也不是按人物把前后几次发言总结到一起。A问、B答、A再回应依次保留，不能把A两次发言跨过B合并。回忆的内容时间标past，当前回想的位置仍保留。
例如：甲暗想还不能透露计划，合上本子说“明天再谈”；乙问“几点”，甲答“九点”。同一episode可以依次包含：甲的具体思想（甲self）；甲合本子并说话（甲self、乙heard/seen）；乙提问（乙self、甲heard）；甲回答（甲self、乙heard）。这个例子只说明归属与先后，不要求每段固定数量。无具体思想内容的附带思索不补出思想，动作修饰随对应内容保留。
每个内容的acquisitions仅对应本条content，不对应整个episode或整个来源段落。角色自己实际做、说、想的经历也列self；别人正常听到/看到列heard/seen，依据公开信息理解可understood。公开发言说的事不自动成为事实。作者背景、未公开身份、具体心理原因不能因为旁人看见动作就一起获得。没有依据确认的角色不列，不等于断言其不知道；不默认章内所有人物都在场。
输出JSON {"scenes":[{"scene":"已有场景id","episodes":[{"contents":[{"actor":"已有实体id或null","forms":["speech/action/thought/narration/uncertain中的适用项"],"about_time":["current/past/future/hypothetical/unknown中的适用项"],"content":"仅本内容的保义表达，叙述人物用{{实体id}}，引语称呼保留","sources":["本场景passage id"],"acquisitions":[{"observer":"实体id","modes":["self/heard/seen/understood中的适用项"]}]}]}]}]}。
保留重要提议、回应、具体思想、决定和变化，不机械穷尽小修饰。episodes与contents按交互推进排列；不跨过他人回应合并主体发言。sources可为多条，引用的原段可能同时包含思想与动作，只是来源上下文；实际交付的是content。无需抄原文、生成新编号、字符位置、跨章关系或心理数值。只做这次第二轮，不另设获取核对任务。'''

SYSTEM = '''你是故事外的案件分析员，阅读叙事材料，按发生过程整理人物的经历。当前任务是第二轮：把第一轮给出的场景进一步整理为连贯交互及其中各人的言行、具体思想和信息获取。

材料：entities提供人物的系统定位；scenes中的context、time_notes提供场景和时间背景；passages按原文顺序提供正文，id用于关联来源。人物称呼的知情以故事里的自我介绍、交谈和揭露为依据。

组织：一个episode容纳一段完整交互，contents依次记录其中有意义的内容。内容的边界由含义和归属决定：同一句原文可以产生多份content，多份content可以引用同一个passage；一份content也可以连用多个passage。每份内容表达一组能够共同归属的事情。具体思想、公开言行各有自己的内容；动作、神态、语气通常附在相应言行里。一问一答沿交互顺序排列，当前回忆在该处记录，回忆中的旧事标记为past。

叙述理解：结合当前视角、相邻句子的思路与行为承接，判断每段表达的归属。第三人称旁白也可以承载角色的具体思想或推论；形式上的叙述口吻与内容的归属分别判断。你可以根据上下文明确的承接关系识别省略了“他想”的思想。角色的推论作为这个角色当时的认知保留，content表达“某角色推测……”；推论所谈事情是否发生，按正文给出的事实程度表达。
事件描写记录实际言行或变化；角色认知记录具体想法、判断、回忆与感受；叙述说明记录作者提供的背景、概括、解释或评价。forms可组合，归属不同的内容在同一episode内分别表达。背景中的人物过往经历和环境事实仍按有意义的材料保留。归属有明确上下文依据时填写对应actor；归属暂不明确时用actor=null、forms=["uncertain"]保留原意，acquisitions=[]，供后续检索衔接。作者说明用narration，获取关系按正文中的实际关联填写。
例：“林舟担心被识破。再问下去，身份就要露馅了。他笑着换了话题。”中，前两句沿同一思路表达林舟的担忧和推断，归入林舟思想；换话题是公开言行，另列内容。同样的“再问下去，身份就要露馅了”，若上下文明确是作者预告后来发展，则作为叙述说明。只出现这句话且视角含混时，可保留为归属待定材料。这项判断依靠上下文语义，格式和人称本身只提供线索。

归属：actor填写这份内容的行为或思想主体；作者的背景说明可用null。acquisitions记录取得这份content的角色及方式。行为主体的自身言行思想记为该角色ID加self；交谈者听到话语记heard，看到表现记seen，根据公开材料理解记understood。取得的对象是这份content所表达的全部内容。具体思想的取得者通常是思想主体，公开言行的取得者结合当时的交谈和在场情况填写。待确认的取得关系可保留为空。

示例：甲心想“我需要准备时间”，合上本子说“明天谈”；乙问“几点”，甲答“九点”。这段交互构成一个episode，依次含四份内容：甲需要准备时间的想法（甲self）；甲合本子说“明天谈”（甲self、乙heard和seen）；乙问“几点”（乙self、甲heard）；甲答“九点”（甲self、乙heard）。前两份内容可引用同一个原文段落。这样的分法保留完整往来，也保留每份内容各自的取得范围。

输出JSON：{"scenes":[{"scene":"场景id","episodes":[{"contents":[{"actor":"实体id或null","forms":["speech/action/thought/narration/uncertain中的适用项"],"about_time":["current/past/future/hypothetical/unknown中的适用项"],"content":"保义表达，叙述人物用{{实体id}}，引语保留原称呼","sources":["passage id"],"acquisitions":[{"observer":"实体id","modes":["self/heard/seen/understood中的适用项"]}]}]}]}]}。

围绕重要提议、回应、具体思想、决定及变化组织内容，详略随经历意义安排。编号分配、原文定位、引用和保存由本地完成。你负责语义内容及其归属，返回上述结构。
'''

def accept(archive,data):
    if data.get('type')=='json_object':data={k:v for k,v in data.items() if k!='type'}
    if set(data)!={'scenes'}:raise ValueError('episode envelope')
    flat=[];groups={}
    for scene in data['scenes']:
        if set(scene)!={'scene','episodes'} or not isinstance(scene['episodes'],list) or not scene['episodes']:raise ValueError('episode fields')
        contents=[];indices=[]
        for episode in scene['episodes']:
            if set(episode)!={'contents'} or not isinstance(episode['contents'],list) or not episode['contents']:raise ValueError('contents fields')
            indices.append(list(range(len(contents),len(contents)+len(episode['contents']))))
            contents.extend(deepcopy(episode['contents']))
        flat.append(dict(scene=scene['scene'],scopes=contents));groups[scene['scene']]=indices
    result=accept_flat(archive,dict(scenes=flat))
    result['schema']='second-pass-experiences-v2'
    for scene in result['scenes']:
        scene['episodes']=[]
        for i,indices in enumerate(groups[scene['id']]):
            eid=f"{scene['id']}:e{i+1:03d}"
            scene['episodes'].append(dict(id=eid,contents=[scene['scopes'][j]['id'] for j in indices]))
            for j in indices:scene['scopes'][j]['episode']=eid
    return result
