"""v26: explain the existing delivery contract by its consumer-visible effect."""
from .second_pass_chapter_scope import SYSTEM as BASE, accept, project_interactions

# Keep source normalization, phase coverage and the reducer unchanged.
SYSTEM = BASE
start = SYSTEM.index('获取：额外角色ID')
end = SYSTEM.index('时间：发生位置', start)
SYSTEM = SYSTEM[:start] + """获取：额外角色ID 途径，可多行。填写“获取：乙 visual”的实际结果是：本地把本项文/附文的全文放进乙在此时取得的材料，并保留visual说明取得方式。auditory/feel/reading/inferred/unspecified同理。你在填写的是角色取得哪份完整内容，以及怎样取得；系统阅读原文的范围与角色取得的范围分别判断。主体中的thinker/feeler/conscious也会让该人物取得本项全文，performer/described仅说明实施或描述对象。
组织方法：先理解完整交互的重要言行、具体思想、背景及变化，再按角色能取得的部分组织【内容】，最后就近填写关系。每填一位取得者，以“这个角色会收到本项全文”为参照核对范围。两部分取得范围相同，可以连同动作和语气合写；两部分取得范围不同，放在同一【交互】的不同【内容】里，保持先后与联系。例如，系统知道的过往背景可以单独粗保留，现场看到的动作按实际观察交付。
获取无表示本项没有额外已建立的取得者，明确自身取得仍由主体复用，其他角色是否知道保持未说明。取得话语时保留谁说了什么及其说法性质；听到某人的说法，与说法里的事已被证实是两件事。
性质：speech/action/thought/feel/narration/uncertain可多选，仅描述内容；文为核心，附文为粗描述，二者同样按本项关系交付。feel可粗保留难分类感受。旁白背景以described及获取无保留在系统，后续有获知依据再建立取得关系。附带思索没有具体思想时可随表达保留原有程度。来源给系统溯源，交互保持连贯，二者都不扩大人物取得范围。
""" + SYSTEM[end:]
start = SYSTEM.index('示例阅读说明')
SYSTEM = SYSTEM[:start] + """完整对照示例：甲曾在海外任职。此刻甲想到抽屉里那封未寄出的信，笑着向在场的乙、丙说“明天再谈”。乙回答“好”。来源u1为任职背景、u2为甲此刻的思想和言语、u3为乙回应，人物a/b/c。
本地消费结果：a得到自己的思想、提议及b的回答；b得到a的提议和自己的回答；c得到双方公开话语。任职背景仍在系统材料里；角色得到的是下面关系所对应的全文。来源可以共享，完整交互保留为一组。
以下是上述示例的完整返回格式；实际整理使用输入的全部场景及阶段：
【交互】
【内容】
来源：u1
主体：a described
性质：narration
时间：past
获取：无
文：{{a}}曾在海外任职。
【内容】
来源：u2
主体：a thinker
性质：thought
获取：无
文：{{a}}想到抽屉里那封未寄出的信。
【内容】
来源：u2
主体：a conscious
性质：speech,action
时间：future
获取：b auditory,visual
获取：c auditory,visual
文：{{a}}笑着向{{b}}和{{c}}提议：“明天再谈。”
【内容】
来源：u3
主体：b conscious
性质：speech
获取：a auditory
获取：c auditory
文：{{b}}回答：“好。”
【完成】
"""
