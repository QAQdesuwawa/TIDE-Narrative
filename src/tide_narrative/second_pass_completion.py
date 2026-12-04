"""Explicit coarse annotations and unresolved core content; no semantic inference."""
from copy import deepcopy
from .second_pass_flat_text import parse as parse_flat, reduce_records, project as project_flat
from .second_pass_dossier_reading import normalize_relations


def parse(text):
    lines=[]; extras=[]; current=None; finished=False
    for raw in text.splitlines():
        line=raw.strip()
        if line in ('【新段】','【续段】'):
            if finished: raise ValueError('record after completion')
            current={'annotations':[], 'unresolved':[]};extras.append(current)
        if raw.startswith(('附述：','未决：')):
            if current is None or finished or not raw[3:].strip():
                raise ValueError('annotation outside record or empty')
            current['annotations' if raw.startswith('附述：') else 'unresolved'].append(raw[3:])
            continue
        if line=='【完成】': finished=True
        # Multiple explicit relationship lines are presentation, not new semantics.
        if line.startswith(('主体：','获取：')) and current is not None:
            key,value=line.split('：',1)
            if key in current:
                i=current[key];old=lines[i].split('：',1)[1]
                values=[v for v in (old,value) if v!='无']
                lines[i]=key+'：'+('; '.join(values) or '无')
                continue
            current[key]=len(lines)
        lines.append(raw)
    rows=parse_flat('\n'.join(lines))
    if len(rows)!=len(extras):raise ValueError('annotation binding mismatch')
    for row,extra in zip(rows,extras):
        row['annotations']=extra['annotations'];row['unresolved']=extra['unresolved']
    return rows


def accept(archive,text):
    rows,changes=normalize_relations(parse(text))
    result=reduce_records(archive,rows)
    scopes=[s for scene in result['scenes'] for s in scene['scopes']]
    pending=set()
    for scope,row in zip(scopes,rows):
        scope['interpretation_status']='pending' if row['unresolved'] else 'complete'
        scope['unresolved']=deepcopy(row['unresolved'])
        scope['annotations']=[dict(id=scope['id']+':note'+str(i+1),content=t,
            source_refs=deepcopy(scope['source_refs']),status='coarse_complete',
            delivery='system_only') for i,t in enumerate(row['annotations'])]
        if row['unresolved']:
            pending.add(scope['id'])
            scope['proposed_acquisitions']=deepcopy(scope['acquisitions'])
            scope['acquisitions']=[]
    # Keep effective legacy access lists consistent with withheld pending scopes.
    for scene in result['scenes']:
        for episode in scene.get('episodes',[]):
            access=[]
            for edge in episode.get('access',[]):
                edge=deepcopy(edge);edge['contents']=[c for c in edge['contents'] if c not in pending]
                if edge['contents']:access.append(edge)
            if 'access' in episode:episode['access']=access
    result['schema']='second-pass-completion-v20'
    result['local_relation_normalizations']=changes
    return result


def project(scene,observer):
    safe=deepcopy(scene)
    for scope in safe['scopes']:
        if scope.get('interpretation_status')=='pending':scope['acquisitions']=[]
    return project_flat(safe,observer)


SYSTEM = """你是故事外的案件分析员，整理连续叙事，供后续按角色使用。entities提供人物定位，scenes提供场景与时间线索，passages提供连续材料及来源代号。
目标是保住具体思想、实际话语、重要行为交互、条件、回应、决定和变化，以及角色之间的信息差。完整交互由同段记录保持联系。记录多少和修饰分类精细程度本身不是质量标准。

处理顺序：
1. 明确核心内容。结合上下文理解谁做、谁说、谁具体想了什么，对谁表达，实际听众或观察者取得了什么。私人具体思想与公开表达可同段保存，各自正文和获取范围明确。引用的说法保留说法性质，想法保留思想归属。实际共同交谈为听众判断提供上下文。
2. 就近保留表达。笑着回答、停顿后说、点头答应可作为完整表达。外显语气动作随正文保留，按整份表达的接收范围判断。
3. 粗粒度完成附带描述。作者对感受、状态、背景的非核心补述，写在相关记录的“附述：”行，可同一局部成组保留；这一行仅保留原意及涉及人物即可。比如神秘强大的感受、心动、满意、念头急转，都可按上下文附着。附述已经完成保存，本地不会为它生成独立事件、获取任务或向听众交付。重要感受如果实际推动决定或改变行为，则仍作为核心内容保存。
4. 真正不能确定的核心主体、内容或取得关系，写“未决：具体缺口”。本地保留该记录但暂不交付，其他完成内容照常使用。附带分类模糊不是未决。没有未决行表示该记录的整理已完成，并非宣称来源内容绝对为真。

本地分别保存正文和附述。每个获取关系只交付本条“文：”的全部内容；附述始终留在系统。材料中“乙听到甲的话后回答”包含两次关联：甲的话交给乙，乙的回答交给甲。当前回答的获取栏记录谁取得这次回答；前一次听到由甲的话保留。已经明确的关系沿用即可。

记录字段及含义：
主体：人物ID 职责标签。performer实施言行，thinker持有具体思想，described为被描述者。多人可重复写主体行；同人多职责用逗号。
性质：speech话语，action动作，thought具体思想，narration重要状态/背景，uncertain未明；可多选。
时间：内容所指current/past/future/hypothetical/unknown；未知时间允许完成。当前说未来安排标future，当前回忆旧事标past，当前言行的位置由原文和记录先后保留。
获取：人物ID 途径。多人可重复写获取行；同人多途径用逗号。visual看到、auditory听到、bodily自身身体感受、reading阅读、inferred角色推断、unspecified已取得但途径未说明。纯thought的thinker自身取得由本地建立，模型填其余取得者，无则填无。言行主体关系已记录谁做了，获取记录这份正文的接收者。重要身体感受填该人物bodily。背景未明确取得时填无，表示没有建立取得关系。

格式如下，按来源推进；第一份写【新段】，同段后续写【续段】，另一完整交互可开新段。来源用输入代号，多来源逗号连接。记录ID、字符定位、关系表本地生成。
【新段】
来源：u1
主体：a performer
性质：action,speech
时间：current
获取：b visual,auditory
文：本条核心内容，叙述人物用{{人物ID}}，引语保留原称呼。
附述：可选作者补述，写明涉及人物和必要前后关系。
未决：仅当本条核心判断确实未解决时填写。
全部结束写【完成】。文、附述可重复行；每行正文使用对应前缀。

完整对照：a林岚、b陈越、c周宁，来源u1：林岚担心陈越发现账本，趁他转身将账本藏进抽屉。陈越转回来，她笑着说：“账本烧了。”周宁也在旁看见动作并听见对话。陈越心动而有所期待，点头回答：“那就按原计划。”他对这个答复颇为满意。
【新段】
来源：u1
主体：a thinker
性质：thought
时间：current
获取：无
文：{{a}}担心{{b}}发现账本。
【续段】
来源：u1
主体：a performer
性质：action
时间：current
获取：无
文：{{a}}趁{{b}}转身，把账本藏进抽屉。
【续段】
来源：u1
主体：a performer
性质：action,speech
时间：current,past
获取：b visual,auditory
获取：c visual,auditory
文：{{b}}转回来后，{{a}}笑着说：“账本烧了。”
【续段】
来源：u1
主体：b performer
性质：action,speech
时间：current
获取：a visual,auditory
获取：c visual,auditory
文：{{b}}点头回答：“那就按原计划。”
附述：{{b}}听到答复时心动且有所期待，对这个答复颇为满意。
【完成】
这个结果保住了隐瞒、公开说法和回应，私人理由没有交给听众。笑容和话语合写，感受作为附述完成保存，未被强制分成独立心理记录。多人的关系逐行填写即可；所有获取行都只针对本条文，不包含附述。
"""


def build_request(previous):
    request=deepcopy(previous)
    request['messages'][0]['content']=SYSTEM
    request.pop('response_format',None)
    return request
