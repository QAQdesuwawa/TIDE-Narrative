"""Existing-material annotations with independently scoped acquisition, v34."""
import copy
import hashlib
import re
from .second_pass_annotations import accept as accept_materials, MODES

SYSTEM = """你是故事外的案件分析员，执行第二轮：在第一轮已有材料上判断主体与角色实际取得范围。完整系统记载、本地编号、引用绑定和时间支架已经保存，你直接标现有文字。第三轮另负责跨段跨章衔接，此次完成整章scenes的第二轮标注。

任务的核心是可见性与信息差：同一事情发生了什么，和各角色实际取得什么，分别成立。好的结果让人读懂重要提议、回应、条件、决定、具体思想和变化，同时每个角色只得到当时实际取得的内容。取得范围相同的动作、语气和话语可合写；取得范围不同的部分保持联系、分别标范围。条数不是好坏标准。

处理顺序：先读完整场景与时间阶段，确认重要交互和具体思想；再判断各角色在场、听见、观察、阅读、感受或推断的范围；最后将同范围的附带动作语气就近保留。没有具体想法的思索过程可以随外显表达保留，有具体未说思想时按私人范围处理。含糊的感受用feel即可，轻微描述不必反复细分类。作者背景保存在系统，角色获知依原文和场景另判。

entities是系统人物索引，含别名不表示人物都知道这些名字；passages是原文，context/phases/time_notes帮助理解。第三人称旁白可能表达角色推论，也可能介绍背景，由上下文判断。角色的说法、回忆和猜测保留来源和性质；别人听到说法并不等于其内容已证实。引语里的“我”属于发话者，原称呼保持原样。对谁说、谈到谁、谁实际听见可以不同；在场公开交谈可按上下文判断受众，隐藏行为和私人内容另按实际获取判断。

【交互】保留完整活动联系，其下多个【标注】描述已有内容。每项写来源（passage代号）、范围（原样连续文字或全段）、主体、性质。完整原文在本地，范围不是新写的正文，也不是独立事件。同源可有多项，跨段内容仍放同一交互。
主体写人物ID及performer/thinker/feeler/conscious/described，可多人、多角色；环境用该场景environment_subject及environment。performer为实施者，thinker为思想持有者，feeler为感受持有者，conscious为明确有意识自身内容，described为描述对象。主体作用于所选范围：明确自身的思想、感受和意识内容本地复用，作者背景不自动变成本人已知。普通实施者与获取关系分开。
性质speech/action/thought/feel/narration/uncertain可多选，只描述内容；性质不决定谁取得。

每个【标注】下面可有多个【取得】：先写取得范围（当前标注内的原样文字，或本范围），再写取得者（人物ID和visual/auditory/internal/reading/inferred/feel/bodily/unspecified，可多行多人、多方式）。取得者只得到取得范围，方式说明途径。局部取得保留材料联系，本地不会按方式替你过滤文字。确认没有额外取得时写取得：未建立，表示尚无取得依据，不表示角色不知道。thinker/feeler/conscious自己的明确范围本地复用，无需重复填自己；公开言行自身取得若未用conscious说明，可在取得块填internal。

时间沿第一轮阶段理解：原文顺序不是自动因果；说话发生于现在，话里提到的过去、未来、假设保留原义。环境变化在其前后活动之间保留，环境是对象、人物是获取者。内容范围和取得范围均可继续展开，不因一个标签已填完就结束整段。

完整对照。a林岚，b陈越，输入u1：“林岚担心账本暴露自己，趁陈越背对着她，把账本藏进抽屉。”u2：“陈越转身后，林岚笑着说：‘账本已经烧了。’陈越听后松了口气，回答：‘那我就放心了。’”
【交互】
【标注】
来源：u1
范围：林岚担心账本暴露自己
主体：a thinker
性质：thought
取得：未建立
【标注】
来源：u1
范围：趁陈越背对着她，把账本藏进抽屉。
主体：a conscious,performer
性质：action
取得：未建立
【标注】
来源：u2
范围：陈越转身后，林岚笑着说：‘账本已经烧了。’
主体：a conscious,performer
性质：speech,action
【取得】
取得范围：林岚笑着说：‘账本已经烧了。’
取得者：b visual,auditory
【标注】
来源：u2
范围：陈越听后松了口气，回答：‘那我就放心了。’
主体：b conscious,performer
性质：speech,action
【取得】
取得范围：本范围
取得者：a visual,auditory
【完成】

这样实际藏匿、私人动机、公开说法和回应仍属于同次交互，陈越取得的是公开说法及外显表现，系统保留实际藏匿；“烧了”是林岚的说法。把笑、开口、说完逐项拆开没有增加信息差；把整段交给陈越则破坏信息差；只概括成“林岚骗了陈越”会丢失具体提议和回应。
局部取得还可用于同一材料内不同通道：u3“甲对乙说‘稍等’，同时向门口招手。”可标甲performer，甲internal取本范围，听见但没看见动作的乙auditory只取“甲对乙说‘稍等’”，门口看见动作的人visual取“向门口招手”。这是同一材料下多个【取得】，不按人数重写材料。实际取得以原文和上下文为准。
正式输出按输入全部场景与阶段推进，交互标记下面直接标注，末尾写【完成】。以上是示例，不是任务内容。
"""

def accept(archive, text):
    material_lines=[];selections=[];current=None;grant=None
    def close_grant():
        nonlocal grant
        if grant is not None:
            if 'range' not in grant or not grant['recipients']:raise ValueError('incomplete acquisition block')
            current['grants'].append(grant);grant=None
    def close_material():
        nonlocal current
        close_grant()
        if current is not None:
            if not current['grants'] and not current['no_extra']:raise ValueError('acquisition not judged')
            if current['grants'] and current['no_extra']:raise ValueError('conflicting acquisition decision')
            material_lines.append('取得：未建立');selections.append(current);current=None
    for raw in text.splitlines():
        line=raw.strip()
        if not line:continue
        if line in ('【交互】','【标注】','【完成】'):
            close_material();material_lines.append(line)
            if line=='【标注】':current={'grants':[],'no_extra':False}
        elif line=='【取得】':
            if current is None:raise ValueError('acquisition outside material')
            close_grant();grant={'recipients':[]}
        elif line.startswith('取得范围：'):
            if grant is None or 'range' in grant:raise ValueError('acquisition range field')
            grant['range']=line.partition('：')[2]
        elif line.startswith('取得者：'):
            if grant is None:raise ValueError('recipient requires explicit acquisition range')
            ident,tags=line.partition('：')[2].strip().split(maxsplit=1)
            modes=[v.strip() for v in re.split('[,，]',tags)]
            if ident not in {e['id'] for e in archive['entities']} or not set(modes)<=MODES:raise ValueError('invalid recipient/mode')
            grant['recipients'].append({'entity':ident,'modes':modes})
        elif line=='取得：未建立':
            if current is None or grant is not None:raise ValueError('empty decision location')
            current['no_extra']=True
        else:
            if current is None or grant is not None:raise ValueError('unexpected field location')
            material_lines.append(raw)
    close_material()
    base=accept_materials(archive,'\n'.join(material_lines))
    # Material parser uses source order. Pair with each wire selection by reparsing
    # each material's source/range identity; never zip against sorted results.
    ordered=[];block=[]
    for line in material_lines:
        if line in ('【交互】','【标注】','【完成】'):
            if block:ordered.append(block);block=[]
        elif line.startswith(('来源：','范围：')):block.append(line)
    units={u['id']:u['text'] for u in archive['units']}
    if len(ordered)!=len(selections):raise ValueError('selection/material count')
    selection_map={}
    for fields,selection in zip(ordered,selections):
        values=dict(v.split('：',1) for v in fields)
        source=values['来源'];original=units[source]
        value=original if values['范围']=='全段' else values['范围']
        key=(source,original.find(value),original.find(value)+len(value))
        if key in selection_map:raise ValueError('duplicate material range; group roles in one annotation')
        selection_map[key]=selection
    deliveries=[]
    for a in base['annotations']:
        picks=selection_map[(a['source'],a['start'],a['end'])]['grants']
        # Existing explicit own-subject scope remains independent of extra access.
        own=copy.deepcopy(a['recipients']);a['recipients']=[]
        scopes=[{'range':'本范围','recipients':own}] if own else []
        scopes+=picks
        for pick in scopes:
            fragment=a['content'] if pick['range']=='本范围' else pick['range']
            pos=a['content'].find(fragment)
            if not fragment or pos<0 or a['content'].find(fragment,pos+1)>=0:raise ValueError('acquisition not unique inside material')
            start=a['start']+pos;end=start+len(fragment)
            for recipient in pick['recipients']:
                key=hashlib.sha256((a['id']+'|'+str(start)+'|'+str(end)+'|'+recipient['entity']).encode()).hexdigest()[:20]
                deliveries.append({'id':'delivery:'+key,'material_ref':a['id'],'source':a['source'],'start':start,'end':end,'content':fragment,'entity':recipient['entity'],'modes':recipient['modes'],'interaction':a['interaction'], 'time_context':delivery_time(a['time_context'])})
    merged={}
    for d in deliveries:
        if d['id'] in merged:merged[d['id']]['modes']=sorted(set(merged[d['id']]['modes'])|set(d['modes']))
        else:merged[d['id']]=d
    base['deliveries']=list(merged.values());base['schema']='existing-material-visibility-v34'
    return base

def delivery_time(context):
    # Phase narrative is system evidence, not a recipient's acquired content.
    return {'scene':context.get('scene'), 'phases':[{k:copy.deepcopy(p[k]) for k in ('id','placement','relation_to_previous','previous') if k in p} for p in context.get('phases',[])]}

def project_interactions(result, entity):
    if result.get('schema')!='existing-material-visibility-v34':raise ValueError('explicit v34 schema required')
    return [copy.deepcopy(d) for d in result['deliveries'] if d['entity']==entity]
