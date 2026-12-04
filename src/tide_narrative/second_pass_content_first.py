"""Content-first wire adapter; preserve every value for the existing reducer."""
from .second_pass_chapter_scope import accept as accept_base, project_interactions


def reorder(text):
    out, block = [], []
    def flush():
        out.extend(x for x in block if not x.startswith(('文：', '附文：')))
        out.extend(x for x in block if x.startswith(('文：', '附文：')))
        block.clear()
    for line in text.splitlines():
        if line.strip() in ('【交互】', '【内容】', '【完成】'):
            flush()
            out.append(line)
        else:
            block.append(line)
    flush()
    return '\n'.join(out)


def accept(archive, text):
    return accept_base(archive, reorder(text))


def adapt(system):
    start = system.index('组织方法与完成标准：')
    end = system.index('获取无表示', start)
    system = system[:start] + """组织方法：passages中的原文是一份共同证据，其中可以同时包含背景、公开行为及具体思想。【交互】把相接的事情放在一起；其中每个【内容】先写从原文中整理出的具体信息，再为这份正文绑定主体及取得者。同一原文可支持多份内容，每份只交付自己写明的信息；相同取得范围的连续动作语气可以合写。
按这个顺序完成本项：来源定位证据，文写本项确切信息，然后主体、性质、时间和获取描述这份信息。系统背景、人物具体思想和公开行为各有自己的取得范围，仍保留在同一交互。好的结果是公开交互连贯，人物所得符合原文，系统材料也保留。
""" + system[end:]
    system = system.replace('每份内容按来源、主体、性质、可选时间、获取、文或附文排列。', '每份内容按来源、文或附文、主体、性质、可选时间、获取排列。')
    pos = system.index('【交互】\n【内容】')
    head, body = system[:pos], system[pos:]
    out, block = [], []
    def flush():
        out.extend(x for x in block if x.startswith('来源：'))
        out.extend(x for x in block if x.startswith(('文：', '附文：')))
        out.extend(x for x in block if not x.startswith(('来源：', '文：', '附文：')))
        block.clear()
    for line in body.splitlines():
        if line.strip() in ('【交互】', '【内容】', '【完成】'):
            flush(); out.append(line)
        else:
            block.append(line)
    flush()
    return head + '\n'.join(out) + '\n'
