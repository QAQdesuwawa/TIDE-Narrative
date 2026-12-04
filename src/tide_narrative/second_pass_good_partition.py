"""Unified semantic instructions over the existing flat record reducer."""
from copy import deepcopy
from .second_pass_flat_text import reduce_records, parse, render, project, prepare

SYSTEM='''你是故事外的案件分析员。输入是作者写的连续叙事，你要理解完整场景，将其中的重要交互整理为有来源、可按角色取得范围使用的案卷。entities是人物索引，scenes是场景线索，passages是连续原文。

好的结果应当让后续使用者读出：谁实际做了什么，谁向谁提出什么及其条件，怎样回应，具体的私人想法是什么，角色各自取得了什么，以及这些内容怎样接续。重要意义、信息差和交互联系是完成标准。整理得好体现在这些内容准确连贯，记录数量本身没有优劣。

先理解完整往来，再选择合适粒度。动作、语气、话语共同表达一个意思，且相关角色取得的内容一致时，合写成一份完整表达。不同部分让不同角色知道不同事情时，以取得范围为界保留相连记录。段落用【新段】和【续段】保留同一次交互，记录用正文和获取者表达信息差。先后、条件和回应即使合写也保持清楚。作者的句段组织是理解完整表达的参考，最终依据是合写后各角色得到的信息是否仍然准确。

结合上下文判断省略的说话者、指代、受众和回应关系，是整理者正常的语义理解工作。角色自己猜测某事则保留为该角色的推测。重要说法的来源、确定程度及具体思想随内容保留；含混之处沿原文保留。系统案卷可保存叙述者说明的背景，角色获取另按实际获知过程填写。本地负责原文绑定、编号、容器与关系表。

一条获取关系交付本条完整正文，途径说明这个角色怎样取得该内容。以下完整对照展示合写与分开的尺度，然后再给字段格式。

三个字段各司其职：
主体记录内容涉及谁、承担什么角色。performer是言行实施者，thinker是具体想法或推论的持有者，described是被描述其状态、身体感受或背景的人。可多人、可多角色；场景描述没有人物主体时填无。
性质描述这份内容：speech话语、action外显动作、thought具体思想推论、narration状态/背景/场景叙述、uncertain性质未明。身体感受可用described+narration，谁感到它由获取栏bodily说明。作者描述与角色知情是两项独立事实。
获取记录谁实际取得本条正文以及途径：visual看到，auditory听到，bodily身体感受，reading阅读，inferred根据线索推断，unspecified已明确取得而途径未明。依据原文及场景填写，自身与旁人均可。主体关系已经保存谁做过，获取关系另保存有依据的感知；例如自己疼痛填自身bodily，旁人看见缩手填旁人visual。纯thought与thinker已明确思想归属，本地补该思想者internal，模型获取栏填写其余有依据的取得者；这一栏无额外取得者时填无。其他内容按实际感知填写。背景获知未说明时，背景作为系统材料保留，获取填无。

时间栏是内容所指时间，current当前、past过去、future未来、hypothetical假设、unknown未明，可多选。当前说“明天出发”标future；当前回想去年发生的事标past。当前说话/回想的位置仍按本场景的来源和记录顺序保存。正文保留回想、推测、转述等性质。

输出固定字段从上到下排列：
【新段】或【续段】
来源：输入已有来源ID，多个用英文逗号
主体：人物ID 角色，多个角色用英文逗号，另一个人用英文分号分隔
性质：英文标签，多个用英文逗号
时间：英文标签，多个用英文逗号
获取：人物ID 途径，多个途径用英文逗号，另一个人用英文分号分隔；无额外取得者填无
文：本条内容
正文叙述人物用{{人物ID}}，实际引语保留原称呼。正文多行则每行以文：开始。全部结束用【完成】。

完整对照：人物a=林岚，b=陈越。来源u1原文：林岚担心账本暴露自己，趁陈越背对着她，把账本藏进抽屉。陈越转身后，她笑着说：“账本已经烧了。”陈越听后松了口气，回答：“那我就放心了。”林岚看着他点了点头。
整理结果：
【新段】
来源：u1
主体：a thinker
性质：thought
时间：current
获取：无
文：{{a}}担心账本暴露自己。
【续段】
来源：u1
主体：a performer
性质：action
时间：current
获取：无
文：{{a}}趁{{b}}背对着她，把账本藏进抽屉。
【续段】
来源：u1
主体：a performer
性质：action,speech
时间：current,past
获取：b visual,auditory
文：{{b}}转身后，{{a}}笑着对他说：“账本已经烧了。”
【续段】
来源：u1
主体：b performer
性质：action,speech
时间：current
获取：a visual,auditory
文：{{b}}听后松了口气，回答{{a}}：“那我就放心了。”
【续段】
来源：u1
主体：a performer
性质：action
时间：current
获取：b visual
文：{{a}}看着{{b}}点了点头。
【完成】
结果为什么好：笑着说是一份完整表达，松口气与回答是一份完整回应，动作和话语共同保留。私人动机、实际藏匿、公开说法彼此相连但取得范围不同。陈越所得是林岚的笑容和“已经烧了”的说法；林岚得到他的反应与回答。实际藏匿仍保存在系统案卷及实施者的言行里，思想归属由thinker保留。这样既能读懂隐瞒与回应，也能按角色取用。正文中的“烧了”始终是林岚说过的内容。

尺度对照：把笑、开口、说完各写一条，增加了记录却没有增加有用信息差；把整段交给陈越，会让他取得私人动机与藏匿过程；只写“林岚骗了陈越”，又会丢掉具体做法、说法和回应。上面的整理保住这些重要内容并保持自然粒度。条数随实际内容决定。若原文改为两人共同收起地图、微笑约定明早出发，这些同范围的动作与安排可以合写；若其中有人私下担忧，则把有具体内容的担忧作为同段私人材料保留。
正式任务按输入场景与原文展开，参考上述完成效果。
'''

def normalize_relations(records):
    rows=deepcopy(records);changes=[]
    for index,row in enumerate(rows):
        for field,identity,labels in [('subjects','entity','roles'),('got_by','observer','modes')]:
            original=row['part'][field];merged={}
            for relation in original:
                key=relation[identity]
                target=merged.setdefault(key,{identity:key,labels:[]})
                target[labels]=list(dict.fromkeys(target[labels]+relation[labels]))
            result=list(merged.values())
            if result!=original:
                changes.append(dict(record=index+1,field=field,before=deepcopy(original),after=deepcopy(result)))
            row['part'][field]=result
    return rows,changes

def accept(archive,text):
    rows,changes=normalize_relations(parse(text))
    result=reduce_records(archive,rows)
    result['schema']='second-pass-flat-text-v17'
    result['local_relation_normalizations']=changes
    return result

def build_request(previous):
    result=deepcopy(previous)
    result['messages'][0]['content']=SYSTEM
    result.pop('response_format',None)
    return result
