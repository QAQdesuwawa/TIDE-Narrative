"""Expand multiple semantic materials from shared source within one experience."""
from copy import deepcopy
from .second_pass_access import prepare,accept as accept_access

SYSTEM='''你是故事外的案件分析员，完成第二轮人物经历整理。第一轮已经提供场景和时间；你沿连续正文把经历里的有意义内容展开，并标明各角色取得什么。
输入entities是人物索引，scenes的context/time_notes给出场景时间，passages给出连续原文与来源id。原文是共同依据。第三人称叙述可以承载角色思想或推论，结合当前视角和前后思路判断归属；作者背景说明作为系统材料保存，归属待定可actor=null。
整理路径：每个episode是一段完整交互。沿原文推进segments，每个segment引用一段或相邻几段原文，其materials持续展开该处有意义的动作、话语、具体思想、推论和背景。一份材料填完后，继续阅读同段其余意思，把需要保留的意思也放进materials。一次可见动作的标注完成的是该动作的归属，整段其余内容仍各有位置。
materials的每项表达一份可共同取得的意思。公开话语与随附动作神态语气可以一起；具体思想、解释性背景各自展开。多个materials共享segment.sources，完整经历由这些材料共同组成。每项的got_by就近说明谁取得这项完整content及途径：self自身经历，heard听到，seen看到，understood根据公开信息理解。actor明确实际言行思想主体，自身经历也列该角色self。系统背景或待定材料可got_by=[]。本地为每项生成稳定编号，绑定这些获取关系。
例如原文：“多年前，甲曾在港口工作。他担心泄露计划，敲了敲桌子说‘改天谈吧’。”同一segment可以展开三份材料：甲曾在港口工作的背景（narration/past，取得关系按上下文，尚未说明可空）；甲担心泄露计划（thought/current，甲self）；甲敲桌并提出改天再谈（action和speech/current，甲self、在场乙seen和heard）。三份都保留在同一经历，引用同一原段。随后乙问时间，甲回答，各自按交互推进继续列出。
角色推论保留“某角色推测”的性质，作者概括保留为说明。具体思想是否归于某角色由上下文判断；原句和材料的数量可不同。重要提议、回应、条件、具体思想和变化优先完整保留，详略随经历意义安排。人物称呼的知情以故事中介绍、交谈和揭露为依据。
输出JSON {"scenes":[{"scene":"已有场景id","episodes":[{"segments":[{"sources":["passage id"],"materials":[{"actor":"实体id或null","forms":["speech/action/thought/narration/uncertain中的适用项"],"about_time":["current/past/future/hypothetical/unknown中的适用项"],"content":"本项的保义内容，叙述人物用{{实体id}}，引语保留原称呼","got_by":[{"observer":"实体id","modes":["self/heard/seen/understood中的适用项"]}]}]}]}]}]}。
segments及materials保留交互推进顺序；同段当前想起的过去内容标past，当前位置保留。got_by指向紧邻这一项content的全部意思，sources是更宽的原文上下文。因果由正文明确表达时保留在内容中。编号、位置、出处和版本由本地完成。'''

def accept(archive,data):
    if data.get('type')=='json_object':data={k:v for k,v in data.items() if k!='type'}
    if set(data)!={'scenes'}:raise ValueError('expansion envelope')
    converted=[];segments={}
    for sc in data['scenes']:
        if set(sc)!={'scene','episodes'} or not sc['episodes']:raise ValueError('scene expansion')
        eps=[];groups=[]
        for ep in sc['episodes']:
            if set(ep)!={'segments'} or not ep['segments']:raise ValueError('segments')
            contents=[];access=[];group=[]
            for seg in ep['segments']:
                if set(seg)!={'sources','materials'} or not seg['materials']:raise ValueError('materials')
                start=len(contents)
                for m in seg['materials']:
                    if set(m)!={'actor','forms','about_time','content','got_by'}:raise ValueError('material fields')
                    if not isinstance(m['got_by'],list):raise ValueError('material recipients')
                    index=len(contents)
                    contents.append(dict({k:deepcopy(v) for k,v in m.items() if k!='got_by'},sources=deepcopy(seg['sources'])))
                    for e in m['got_by']:
                        if set(e)!={'observer','modes'}:raise ValueError('recipient fields')
                        access.append(dict(deepcopy(e),contents=[index]))
                group.append(list(range(start,len(contents))))
            eps.append(dict(contents=contents,access=access));groups.append(group)
        converted.append(dict(scene=sc['scene'],episodes=eps));segments[sc['scene']]=groups
    r=accept_access(archive,dict(scenes=converted));r['schema']='second-pass-source-expansion-v6'
    for sc in r['scenes']:
        for ep,groups in zip(sc['episodes'],segments[sc['id']]):
            ep['source_groups']=[[ep['contents'][j] for j in g] for g in groups]
    return r
