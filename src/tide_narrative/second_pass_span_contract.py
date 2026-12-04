"""v32: empty containers, authored system prose, explicit empty acquisition."""
from .second_pass_span_output import SYSTEM as BASE, accept as accept_base, project_interactions

SYSTEM = BASE.replace(
    '【交互】保持完整活动及先后；【内容】保存系统记载；',
    '【交互】是纯分组标记，后面直接开始【内容】，活动叙述写在内容的文字段；【内容】保存系统记载；')
SYSTEM = SYSTEM.replace(
    '先写系统正文，再根据原文及上下文判断各角色实际得到哪些内容，从刚写的正文中选原样连续片段。',
    '先依据原文写保义整理的系统正文：可以清理修辞、展开明确指代、分写不同人物，保留事实、引语及信息差；本地仍保存原文作为依据。然后判断各角色取得什么，从这份已经写好的系统正文中选连续片段。片段与系统正文逐字一致即可，系统正文不要求逐字等于原文。整理与引用是不同职责。')
SYSTEM = SYSTEM.replace(
    '无已确认取得者的内容仍保存于系统，不推断角色不知道。',
    '每份内容的取得判断有两种返回：有已建立取得就写相应取得块；本次未建立取得则写“取得：未建立”，内容仍保存在系统，角色知情保持未说明。空着未填表示本项尚未完成取得判断。')
SYSTEM = SYSTEM.replace(
    '再接零到多个【取得】块。',
    '再接一个或多个【取得】块，或者单独一行“取得：未建立”。')
SYSTEM = SYSTEM.replace('a是甲，b是乙，环境s1:environment。',
    'u3：“甲早年从事过航海。”a是甲，b是乙，环境s1:environment。')
pos = SYSTEM.rfind('【完成】')
SYSTEM = SYSTEM[:pos] + """【内容】
来源：u3
文：{{a}}早年从事过航海。
主体：a described
性质：narration
时间：past
取得：未建立
""" + SYSTEM[pos:]


def accept(archive, text):
    output, states = [], []
    active = False
    has_acquisition = False
    empty = False
    finished = False
    def close():
        if active:
            if has_acquisition == empty:
                raise ValueError('missing or conflicting acquisition decision')
            states.append('established' if has_acquisition else 'not_established')
    for raw in text.splitlines():
        line = raw.strip()
        if not line: continue
        if finished: raise ValueError('trailing content')
        if line in ('【交互】','【内容】','【完成】'):
            close()
            active = line == '【内容】'
            has_acquisition = empty = False
            finished = line == '【完成】'
            output.append(raw)
        elif not active:
            raise ValueError('container has no body')
        elif line == '取得：未建立':
            if empty: raise ValueError('duplicate acquisition decision')
            empty = True
        else:
            if line == '【取得】': has_acquisition = True
            output.append(raw)
    if not finished: raise ValueError('incomplete response')
    result = accept_base(archive, '\n'.join(output))
    if len(states) != len(result['span_bindings']): raise ValueError('decision binding')
    for bound, state in zip(result['span_bindings'], states):
        bound['acquisition_decision'] = state
    result['schema'] = 'second-pass-span-contract-v32'
    return result
