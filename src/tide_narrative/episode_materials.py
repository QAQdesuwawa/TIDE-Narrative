"""Episode-sized system materials; not recipient memories."""
from .lean_materials import accept as locate

SYSTEM = '''你是整理叙事材料的案件分析员，在故事外还原人物经历，不扮演人物。
把连续原文整理成完整经历：围绕一段有意义的交互、选择或遭遇组织，保留重要提议、回应、条件、决定和变化，保留它们的先后。不要按每个动词、语气或自然段各建一条经历；也不要把不同进展压成一句泛泛概括。无需规定经历数量。
每段经历内部按原文进展保留parts。人物的连续言行可合成一个part，动作神态语气附在其所说明的表达里面，不逐词建项。作者未写具体思想的附带思索可以随言行保留；确实写出的私人思想与外显言行用不同part保留，不能把思想转成说过的话。必要的私人内容范围划分不是另造经历。
输出JSON {"experiences":[{"parts":[{"actor":"entities已有ID或null","kind":"expressed/inner/context/uncertain","content":"保义整理的经历内容","text":["支持该内容的连续原文片段"]}]}]}。
actor指这一部分言行或思想的主体，多个主体回应可分别保留，不把引语我你换成分析员。expressed表示实际说话及外显行为，不代表在场所有人都获得；inner是具体私人想法、回想或内部判断；context是叙述背景而非默认公开知识，不能确定用uncertain。没有证据不补接收者、因果或结果。人物说法保持说法，不升级成已经发生。
content允许去掉文学重复并保义转述，提到参与实体使用{{实体ID}}，引号只用于保真的原话，不编新台词。关键条件和改变做法的依据要保留；非关键修饰可随经历概括，不必全部逐词重述。text保留支持整理的原文范围，不是给人物交付的全文；混合段里inner和expressed分别选取相应内容，不因同段直接复制给两者。被其他内容隔开的原文分成多个片段，不能拼造原文。完整原文另外归档，未摘录不代表删除。
本地分配经历和部分编号、定位原文引用；不用生成编号、字符位置、语法标签、知情关系、重要性分数或推理解释。此处是系统材料，不是角色个人记忆；系统真名和叙述背景不等于角色已知。'''


def accept(payload, data):
    if not isinstance(data, dict) or set(data) != {'experiences'} or not isinstance(data['experiences'], list):
        raise ValueError('episode shape')
    episodes = []; pending = []
    kinds = dict(expressed='action', inner='thought', context='description', uncertain='uncertain')
    for i, episode in enumerate(data['experiences'], 1):
        if set(episode) != {'parts'} or not isinstance(episode['parts'], list) or not episode['parts']:
            raise ValueError('episode parts')
        eid = f'e{i:04d}'; parts = []
        for j, part in enumerate(episode['parts'], 1):
            if set(part) != {'actor', 'kind', 'content', 'text'} or part['kind'] not in kinds:
                raise ValueError('episode part fields')
            if not isinstance(part['content'], str) or not part['content'].strip():
                raise ValueError('empty account')
            pid = f'{eid}:p{j:03d}'
            resolved = locate(payload, dict(items=[dict(actor=part['actor'], kind=kinds[part['kind']], text=part['text'])]))
            parts.append(dict(id=pid, **part, source_refs=resolved['items'][0]['source_refs']))
            pending.extend(dict(x, item=pid) for x in resolved['pending'])
        episodes.append(dict(id=eid, parts=parts))
    return dict(schema='episode-materials-experiment-v1', experiences=episodes, pending=pending, personal_memory=False)
