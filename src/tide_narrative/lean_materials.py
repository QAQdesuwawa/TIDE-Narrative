"""Experimental semantic-only extraction; IDs and exact offsets are local."""
SYSTEM = '''你是整理叙事材料的案件分析员，从故事外还原原文写了什么，不扮演人物。
只整理：谁做了什么、谁说了什么、谁具体想了什么。保留有意义的动作、神态、语气和具体内容；沿原文组织，不用把每个修饰拆成一项，也不要压缩掉细节。没有具体思想内容的附带思索可以随言行保留；有明确未说出口的思想时，和公开话语分清。不得从说的话补造内心。
输出JSON {"items":[{"actor":"已有实体ID或null","kind":"action/speech/thought/description/uncertain","text":["该项所对应的连续原文片段"]}]}。
actor是行为主体、说话者、思想持有者或描述对象，按entities复用；不能确定留null。kind只说明原文内容性质，不判断谁看见听见，也不判断陈述为真。背景或无法归为言行思想的描述可用description，性质不明确用uncertain。
text直接选取原文，保留原词和称呼；被其他内容隔开的片段分开列，不能拼造新句。语义范围由你选，本地负责查找原文位置、分配编号和生成引用；不用输出编号、位置、解释、语法标签、获知关系或改写摘要。原文真名只是系统定位材料，不表示其他角色知道。'''


def accept(payload, data):
    if not isinstance(data, dict) or set(data) != {'items'} or not isinstance(data['items'], list):
        raise ValueError('lean items')
    entities = {e['id'] for e in payload['entities']}
    result = []; pending = []
    for i, item in enumerate(data['items'], 1):
        if set(item) != {'actor', 'kind', 'text'} or item['actor'] not in entities | {None}:
            raise ValueError('lean item fields/actor')
        if item['kind'] not in {'action', 'speech', 'thought', 'description', 'uncertain'}:
            raise ValueError('lean kind')
        if not isinstance(item['text'], list) or not item['text']:
            raise ValueError('lean text')
        refs = []
        for text in item['text']:
            if not isinstance(text, str) or not text:
                raise ValueError('lean empty span')
            matches = []
            for unit in payload['units']:
                start = 0
                while (at := unit['text'].find(text, start)) >= 0:
                    matches.append(dict(source=unit['id'], start=unit['start']+at,
                                        end=unit['start']+at+len(text), quote=text))
                    start = at+1
            if len(matches) == 1:
                refs.append(matches[0])
            else:
                pending.append(dict(item=f'm{i:04d}', text=text, matches=matches,
                                    reason='missing' if not matches else 'ambiguous'))
        result.append(dict(id=f'm{i:04d}', **item, source_refs=refs))
    return dict(schema='lean-materials-experiment-v1', items=result, pending=pending,
                personal_memory=False)
