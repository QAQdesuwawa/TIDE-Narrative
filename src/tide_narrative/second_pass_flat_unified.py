"""Unified semantic instructions over the existing flat record reducer."""
from copy import deepcopy
from .second_pass_flat_text import accept as accept_flat, parse, render, project, prepare

SYSTEM='''你是故事外的案件分析员，把连续叙事整理成可供角色使用的材料。entities给人物ID，scenes给场景，passages给原文及来源ID。你负责理解重要言行、具体想法、状态和变化；本地负责编号、原文绑定、容器和关系表。

先理解完整交互，再按实际取得范围写连续记录。同一交互用一个【新段】及多个【续段】保存在一起。一条记录是一份其获取者能够取得全文含义的内容：共同听见的话可连写，取得范围一致的动作语气可附在话里；具体私人理由与公开表述分为同段的两条。性质可以多选，表示这份内容的表达方式；获取范围决定这份内容的边界。详略围绕重要提议、回应、具体思想、决定和变化，附带思索、轻微神态随对应内容保留。

三个字段各司其职：
主体记录内容涉及谁、承担什么角色。performer是言行实施者，thinker是具体想法或推论的持有者，described是被描述其状态、身体感受或背景的人。可多人、可多角色；场景描述没有人物主体时填无。
性质描述这份内容：speech话语、action外显动作、thought具体思想推论、narration状态/背景/场景叙述、uncertain性质未明。身体感受可用described+narration，谁感到它由获取栏bodily说明。作者描述与角色知情是两项独立事实。
获取记录谁实际取得本条正文以及途径：visual看到，auditory听到，bodily身体感受，reading阅读，inferred根据线索推断，unspecified已明确取得而途径未明。依据原文及场景填写，自身与旁人均可。主体关系已经保存谁做过，获取关系另保存有依据的感知；例如自己疼痛填自身bodily，旁人看见缩手填旁人visual。纯thought与thinker已明确思想归属，本地补该思想者internal，模型获取栏填写其余有依据的取得者；这一栏无额外取得者时填无。其他内容按实际感知填写。背景获知未说明时，背景作为系统材料保留，获取填无。

时间栏是内容所指时间，current当前、past过去、future未来、hypothetical假设、unknown未明，可多选。当前说“明天出发”标future；当前回想去年发生的事标past。当前说话/回想的位置仍按本场景的来源和记录顺序保存。正文保留回想、推测、转述等性质。

输出固定字段从上到下排列：
【新段】或【续段】
来源：输入已有来源ID，多个用英文逗号
主体：人物ID 角色，另一个人用英文分号分隔
性质：英文标签，多个用英文逗号
时间：英文标签，多个用英文逗号
获取：人物ID 途径，另一个人用英文分号分隔；无额外取得者填无
文：本条内容
正文叙述人物用{{人物ID}}，实际引语保留原称呼。正文多行则每行以文：开始。全部结束用【完成】。

示例人物a=林岚，b=陈越，c=周宁；来源u1：林岚以前修过这座桥。此刻她手指发麻，担心备用绳索已经断了，而同伴尚不知情；她收起地图说“明早再走”。陈越在旁看见动作并听见安排，周宁在墙后只听见安排。
【新段】
来源：u1
主体：a described
性质：narration
时间：past
获取：无
文：{{a}}以前修过这座桥。
【续段】
来源：u1
主体：a described
性质：narration
时间：current
获取：a bodily
文：{{a}}手指发麻。
【续段】
来源：u1
主体：a thinker
性质：thought
时间：current
获取：无
文：{{a}}担心备用绳索已经断了，同伴尚不知情。
【续段】
来源：u1
主体：a performer
性质：action
时间：current
获取：b visual
文：{{a}}收起地图。
【续段】
来源：u1
主体：a performer
性质：speech
时间：future
获取：b auditory; c auditory
文：{{a}}说：“明早再走。”
【完成】
这五条属于同段。主体保存林岚的言行及状态归属；获取保存各人有依据的感知。林岚的纯思想由本地补internal，身体感受已填写bodily；陈越取得动作与安排，周宁取得安排；过去修桥保留为系统背景。正式任务沿输入原文展开。
'''

def accept(archive,text):
    result=accept_flat(archive,text)
    result['schema']='second-pass-flat-text-v15'
    return result

def build_request(previous):
    result=deepcopy(previous)
    result['messages'][0]['content']=SYSTEM
    result.pop('response_format',None)
    return result
