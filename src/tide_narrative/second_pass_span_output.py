"""Second-pass wire for explicit acquisition fragments, without whole-record grants."""
import re
from .second_pass_content_first import accept as accept_system
from .acquisition_spans import bind, project

SYSTEM = """你是故事外的案件分析员，整理输入的整章叙事，形成系统材料及各角色实际获得的内容。scenes中的全部场景和阶段都是此次范围，处理到末尾再写【完成】。
输入entities是系统人物索引，名字对应实体，不表示角色都知道这些称呼。passages是原文；context、phases、time_notes帮助理解时间和上下文。保留重要提议、回应、决定、具体思想、背景与环境变化。按原文的信息差组织，不要求逐个小动作独立记录。
输出分三层：【交互】保持完整活动及先后；【内容】保存系统记载；其下的【取得】指定某些角色实际取得的正文片段。系统正文可以同时保留背景、私想和公开动作，不会整项交给角色。每个取得块只交付“片段”行的文字，同一片段可有多位取得者。自己的思想、感受及言行同样按取得片段保存。
先写系统正文，再根据原文及上下文判断各角色实际得到哪些内容，从刚写的正文中选原样连续片段。不同范围分别写取得块，编号与字符位置由本地定位。共同取得的同一信息只写一次片段、多行取得者。片段可含连续动作和语气，范围按信息差确定。取得表示获得信息，听到某人的说法仍保留说话者及说法性质，未变成事情已经证实。
系统记载的主体仅说明谁做、谁想或描述谁，本身不产生交付。角色所获片段可以小于系统记载；系统保留全部原文依据及交互联系。无已确认取得者的内容仍保存于系统，不推断角色不知道。
来源用输入passage ID，可逗号分隔；也可用已有环境材料ID，本地回指原文。主体写输入人物ID加thinker/feeler/conscious/performer/described，可多行或逗号多标签。环境主体固定写“输入environment_subject environment”，例如“s1:environment environment”；环境是描述对象，取得者仍是人物。
性质为speech/action/thought/feel/narration/uncertain，可多选，仅分类。时间复用第一轮阶段；可选时间行past/future/hypothetical/unknown说明内容指向，不改当前发言的发生位置。来源序不自动等于因果。
正文人物用{{ID}}；引语保留原称呼。取得者格式为人物ID加visual/auditory/feel/internal/reading/inferred/unspecified，可逗号多途径。internal用于其自己的具体思想或意识到的自身言行。主体、性质和取得方式各描述不同事情。
格式依次为【交互】、【内容】、来源、文、主体、性质、可选时间，再接零到多个【取得】块。每个取得块为片段、多行取得者。下一【内容】或【交互】结束前面的块。全部结束一次【完成】。
示例原文u1：“甲担心抽屉里的信被发现，笑着对在场的乙说‘明天再谈’。”u2：“灯灭了，乙看见灯灭。”a是甲，b是乙，环境s1:environment。甲获得自己的思想与表达，乙获得公开表达及灯灭。系统记载保留联系：
【交互】
【内容】
来源：u1
文：{{a}}担心抽屉里的信被发现，笑着对{{b}}说：“明天再谈。”
主体：a thinker,conscious
性质：thought,speech,action
【取得】
片段：{{a}}担心抽屉里的信被发现，笑着对{{b}}说：“明天再谈。”
取得者：a internal
【取得】
片段：笑着对{{b}}说：“明天再谈。”
取得者：b visual,auditory
【内容】
来源：u2
文：屋内灯光熄灭。
主体：s1:environment environment
性质：narration
【取得】
片段：屋内灯光熄灭。
取得者：b visual
【完成】
"""


def accept(archive, text):
    lines, selections = [], []
    current = None
    acquisition = None
    active = False
    def end_acquisition():
        nonlocal acquisition
        if acquisition is not None:
            if not acquisition.get('text') or not acquisition['recipients']:
                raise ValueError('incomplete acquisition')
            current.append(acquisition)
            acquisition = None
    for raw in text.splitlines():
        line = raw.strip()
        if not line:
            continue
        if line in ('【交互】', '【内容】', '【完成】'):
            end_acquisition()
            if active:
                lines.append('获取：无')
                active = False
            if line == '【内容】':
                current = []
                selections.append(current)
            lines.append(line)
            if line == '【内容】': active = True
        elif line == '【取得】':
            if current is None: raise ValueError('acquisition outside content')
            end_acquisition()
            acquisition = dict(recipients=[])
        elif line.startswith('片段：'):
            if acquisition is None or 'text' in acquisition: raise ValueError('fragment field')
            acquisition['text'] = raw[3:]
        elif line.startswith('取得者：'):
            if acquisition is None: raise ValueError('recipient outside acquisition')
            entity_pattern = '|'.join(re.escape(e['id']) for e in archive['entities'])
            rows = re.split(r'[,;]\s*(?=(?:' + entity_pattern + r')\s)', line[4:])
            for row in rows:
                parts = row.strip().split(maxsplit=1)
                if len(parts) != 2: raise ValueError('recipient syntax')
                acquisition['recipients'].append(dict(observer=parts[0], modes=[v.strip() for v in parts[1].split(',')]))
        else:
            if acquisition is not None or line.startswith('获取：'):
                raise ValueError('unexpected span wire field')
            lines.append(raw)
    end_acquisition()
    result = accept_system(archive, '\n'.join(lines))
    scopes = [s for scene in result['scenes'] for s in scene['scopes']]
    if len(scopes) != len(selections): raise ValueError('content binding')
    ids = {e['id'] for e in archive['entities']}
    result['span_bindings'] = []
    for s, picks in zip(scopes, selections):
        s['acquisitions'] = []
        s.pop('own_content_basis', None)
        result['span_bindings'].append(bind(s, picks, ids))
    for scene in result['scenes']:
        for episode in scene['episodes']: episode['access'] = []
    result['schema'] = 'second-pass-span-output-v31'
    return result


def project_interactions(result, observer):
    out = []
    for group in result['interactions']:
        contents = [v for b in result['span_bindings'] if b['system_record']['id'] in group['contents']
                    for v in project(b, observer)]
        if contents: out.append(dict(interaction=group['id'], contents=contents))
    return out
