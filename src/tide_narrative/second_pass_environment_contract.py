"""Narrow v28 prompt adaptation: make environment field positions explicit."""
from .second_pass_chapter_scope import accept, project_interactions


def adapt(system):
    old = "环境用输入environment_subject和environment。"
    new = ("环境主体行写为‘主体：环境对象ID environment’，例如‘主体：s1:environment environment’。"
           "前一项取输入environment_subject，后一项固定写environment，表示描述环境；"
           "described用于人物被描述关系。环境对象可以承载各阶段的状态与变化，"
           "本地保留时间关联。来源填原文passage ID或已有环境材料ID。"
           "获取行填写实际获得内容的人物及途径；环境对象是描述对象，不是取得者。")
    if system.count(old) != 1:
        raise ValueError("environment prompt anchor")
    system = system.replace(old, new, 1)
    old_example = "来源u1为任职背景、u2为甲此刻的思想和言语、u3为乙回应，人物a/b/c。"
    new_example = ("随后屋内灯光熄灭，乙看见灯灭了。来源u1为任职背景、u2为甲此刻的思想和言语、"
                   "u3为乙回应、u4为灯灭及乙看见，人物a/b/c，环境对象s1:environment。")
    if system.count(old_example) != 1:
        raise ValueError("environment example anchor")
    system = system.replace(old_example, new_example, 1)
    system = system.replace("c得到双方公开话语。", "c得到双方公开话语；b还得到灯光熄灭的变化。", 1)
    pos = system.rfind("【完成】")
    return system[:pos] + """【内容】
来源：u4
主体：s1:environment environment
性质：narration
获取：b visual
文：屋内灯光熄灭。
""" + system[pos:]
