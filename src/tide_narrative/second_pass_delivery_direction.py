"""Unified semantic instructions over the existing flat record reducer."""
from copy import deepcopy
from .second_pass_flat_text import reduce_records, parse, render, project, prepare

SYSTEM='''你是故事外的案件分析员。输入是作者写的连续叙事，你要理解完整场景，将其中的重要交互整理为有来源、可按角色取得范围使用的案卷。entities是人物索引，scenes是场景线索，passages是连续原文。

好的结果应当让后续使用者读出：谁实际做了什么，谁向谁提出什么及其条件，怎样回应，具体的私人想法是什么，角色各自取得了什么，以及这些内容怎样接续。重要意义、信息差和交互联系是完成标准。整理得好体现在这些内容准确连贯，记录数量本身没有优劣。

处理顺序（判别从明确到较粗，完整交互始终保留）：
第一层，先落明确内容。按上下文确定实际行为、明确说出的话、有具体内容的思想和推论，保存主体、条件、回应与先后。具体私人内容与公开表达有不同取得范围时，分别放在同一段。完成标准是重要交互和信息差准确。
第二层，附带表现就近结合。直接修饰言行的笑容、停顿、语气等，与该言行一起保存；“轻松地说”就是一份带语气的话语，“思索片刻后回答”可以是一份带过程的回答。完成标准是表达完整，取得范围与整份表达一致；这里无需精分情绪、神态与心理活动。
第三层，作者补充的感受、状态、背景及场景描写，采用较粗的叙述材料。同一局部交互中、同一人物的这些描述可以集中成一条，保留它们相对于言行的先后措辞；具体思想、说话、关键变化仍按前两层单独保留。此处填写described、narration、获取无即可完成：这是系统保留的叙述，不是人物已获知的材料。分类精度停在这一层。例如“心中感到神秘强大”“念头急转”“对回应满意”，按其所属人物和局部交互就近集中保留，词语数量不决定记录数量。
重要感受有明确作用时按第一层处理：如疼痛加剧促使角色结束谈话，保留自身感受与结束表达的联系；感受取得填自身bodily，通知取得填听众。作者讲述的方式本身不决定角色知情。
最后，将这些内容按先后放进同段，用【新段】和【续段】保存联系。获取关系只交付对应记录；同段叙述材料与公开内容并存。不同角色获得的范围准确，就完成该处处理。明确落位的内容沿用结果继续向下整理。

上下文支持的省略指代、受众及回应由整理者理解。明确的共同交谈中，公开表达的接收范围按参与情境判断；原文交代的隐瞒、离场或感知阻隔决定相应差别。具体秘密、思想和重要变化优先，附带描写保留自然粒度。本地负责来源绑定、编号与关系表。

一条获取关系交付本条完整正文，途径说明这个角色怎样取得该内容。以下完整对照展示合写与分开的尺度，然后再给字段格式。

字段按已经确定的内容落点填写：
公开言行：主体是实施者performer；性质speech或action，动作与话语合写用action,speech；获取填写当前这份言行的实际接收者及途径。
具体私人思想：主体thinker，性质thought，获取无。这个“无”表示没有额外接收者，本地已经根据thinker保存思想者自己的内容。
重要身体感受：主体described，性质narration，获取填感受者bodily。
第三层叙述：人物described，性质narration，获取无；纯环境的主体也填无。
同一条可以涉及多个人、多种性质。上述落点说明内容职责，作者叙述口吻与角色获知是两回事。

获取关系的方向是“本条内容 → 接收它的角色”。来源中的“听后回答”“看了一眼后说”提供当前反应的语境；其中已经指向前一份话语或动作的获取，属于前一份内容的接收关系。当前条只填写当前言行交给谁。例如甲说地址，乙听后点头答应：甲的话填写乙听到；乙的回应填写甲看到/听到。乙先前听过地址已经在甲的话中保存。两条按先后相连即可。
visual是看到本条外显内容，auditory是听到本条话语，bodily是自身身体感受，reading是阅读，inferred是角色根据线索推断，unspecified是明确取得而途径未明。每个接收者取得本条正文表达的内容；用性质标签不改变这个范围。公共表达的附带动作语气按共同交谈情境一起判断，私人具体内容和作者补述按前述独立落点保留。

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
另一组落位对照，人物与前例相同，来源u2：林岚对陈越的认真相当满意，轻松地说：“没问题。”又重复了一遍地址。
【新段】
来源：u2
主体：a described
性质：narration
时间：current
获取：无
文：{{a}}对{{b}}的认真相当满意。
【续段】
来源：u2
主体：a performer
性质：speech
时间：current
获取：b auditory
文：{{a}}轻松地回答{{b}}：“没问题。”又重复了一遍地址。
【完成】
这份整理已经完成：作者补述的满意作为同段叙述保留；听众所得是带轻松语气的答复和地址。若原文改为“林岚说：我对你的认真很满意”，满意就是说话内容，随话语交付。若改为“林岚心想：他已经相信了我的谎话”，则是具体私人思想，按第一层保存。三种落点依据表达关系，不依赖把“满意”裁定成唯一心理类别。

粗粒度成组的完整例子（人物沿用a、b，来源u3）：陈越听到林岚的请求，一阵心动，心里已有几分期待。他点头说：“可以。”说完，他对这次机会颇为满意。
【新段】
来源：u3
主体：b described
性质：narration
时间：current
获取：无
文：{{b}}听到请求时心动并有所期待；答应后，对这次机会颇为满意。
【续段】
来源：u3
主体：b performer
性质：action,speech
时间：current
获取：a visual,auditory
文：{{b}}点头回应{{a}}的请求：“可以。”
【完成】
这里心动、期待、满意集中为同一局部交互的叙述，前后关系在正文中保留；林岚所得是点头及答应。请求本身若在前文已整理，陈越听到请求的关系沿用前文。这就是粗粒度保留的完成结果。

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
    result['schema']='second-pass-flat-text-v19'
    result['local_relation_normalizations']=changes
    return result

def build_request(previous):
    result=deepcopy(previous)
    result['messages'][0]['content']=SYSTEM
    result.pop('response_format',None)
    return result
