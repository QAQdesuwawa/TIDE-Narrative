"""Lossless evidence references. No semantic classification or identity inference."""
from copy import deepcopy

SCHEMA = 'chapter-evidence-pool-v1'
ROLE_SCHEMA = 'chapter-evidence-pool-v2'


def pack(data):
    """Offline migration/measurement only; never call a model to compact a reply."""
    out = deepcopy(data)
    pool = {}
    lookup = {}

    def refs(items):
        result = []
        for item in items:
            if set(item) != {'source', 'quote'}:
                raise ValueError('evidence pool requires source and quote')
            key = (item['source'], item['quote'])
            if key not in lookup:
                eid = f'e{len(pool)+1}'
                lookup[key] = eid
                pool[eid] = deepcopy(item)
            result.append(lookup[key])
        return result

    for claim in out['claims']:
        claim['evidence'] = refs(claim['evidence'])
        if 'delivered' in claim['value']:
            claim['value']['delivered'] = refs(claim['value']['delivered'])
        if claim.get('depends') == []:
            del claim['depends']
    for edge in out['discourse']:
        edge['evidence'] = refs(edge['evidence'])
    if out.get('revoke') == []:
        del out['revoke']
    out.update(schema=SCHEMA, evidence_pool=pool)
    return out


def expand(data):
    if data.get('schema') not in {SCHEMA,ROLE_SCHEMA}:
        raise ValueError('evidence transport schema')
    out = deepcopy(data)
    out.pop('schema')
    pool = out.pop('evidence_pool')
    if not isinstance(pool, dict):
        raise ValueError('evidence pool')
    for item in pool.values():
        if not isinstance(item, dict) or set(item) != {'source', 'quote'} or any(not isinstance(item[k], str) or not item[k] for k in item):
            raise ValueError('evidence pool entry')

    def hydrate(ids):
        if not isinstance(ids, list) or not ids:
            raise ValueError('empty evidence references')
        if any(not isinstance(i, str) or i not in pool for i in ids):
            raise ValueError('unknown evidence reference')
        return [deepcopy(pool[i]) for i in ids]

    for claim in out['claims']:
        claim['evidence'] = hydrate(claim['evidence'])
        claim.setdefault('depends', [])
        if 'delivered' in claim['value']:
            claim['value']['delivered'] = hydrate(claim['value']['delivered'])
    for edge in out['discourse']:
        edge['evidence'] = hydrate(edge['evidence'])
    out.setdefault('revoke', [])
    return out


def prompt(legacy):
    """Replace the wire contract and example, retaining existing semantic rules."""
    start = legacy.index('输出合同：')
    end = legacy.index('其他kind同样', start)
    end = legacy.index('\n', end)
    contract = '''输出合同：只返回一个JSON对象，schema="chapter-evidence-pool-v1"，包含evidence_pool、materials、claims、discourse；仅需撤销旧判断时给revoke。
evidence_pool为{e编号:{source:原文编号,quote:逐字片段}}，同一来源同一片段只写一次。每项claim={id,kind,value,evidence:[e编号]}，确实依赖旧判断时加depends。knowledge.delivered也是[e编号]，但选择的是该人物实际获知的片段，不是自动复制evidence。discourse.evidence同样引用池。证据支持与知情仍分别选择。
materials每项{id,subjects,kinds,content,sources}，kinds为内心/行为/话语/现场/书面内容。编号只需本次可引用的局部ID；全局命名空间、引用展开、原文定位、版本、导出和人物视图都由本地完成，不输出这些派生数据。
结构示例：{"schema":"chapter-evidence-pool-v1","evidence_pool":{"e1":{"source":"u0001","quote":"实际原文"}},"materials":[{"id":"m1","subjects":["原称呼"],"kinds":["内心"],"content":"实际内容","sources":["u0001"]}],"claims":[{"id":"j1","kind":"entity","value":{"label":"原称呼"},"evidence":["e1"]},{"id":"j2","kind":"aspect","value":{"at":"m1","actor":"j1","category":"thought","content":"实际想法","source_mode":"thought"},"evidence":["e1"]}],"discourse":[]}
interaction.value={participants:[人物ID],phases:[{id:阶段ID,materials:[材料ID]}],before:[[较早阶段ID,较晚阶段ID]]}；knowledge.value={actor:人物ID,at:获知材料ID,acquisition:原文明示方式,delivered:[e编号],interaction:交互判断ID（可省）,phase:阶段ID（可省）}。
其他kind使用同一引用外壳，value如下：'''
    result = legacy[:start] + contract + legacy[end:]
    replacements = {
        '每条claim附evidence逐字原文和depends旧判断ID。evidence.source用本章u编号或context.sources编号；depends只写真正依赖的旧判断。':
        '每条claim的evidence引用证据池；池内source用本章u编号或context.sources编号。depends只写真正依赖的旧判断，可省空数组。',
        '这些类型都使用相同五字段外壳。': '这些类型使用同一引用外壳。',
        '外层仍为id/kind/value/evidence/depends。': '外层为id/kind/value/evidence及可选depends。',
        'evidence和depends仍属于每条判断外壳': 'evidence及可选depends仍属于每条判断外壳',
        'evidence:[{source,quote}]}': 'evidence:[e编号]}',
    }
    for old, new in replacements.items():
        result = result.replace(old, new)
    result = result.replace('author/time/place/state的actor为null；个人部分使用已知人物ID。',
        'actor只承载本人经历归属；author/time/place/state的actor为null。描述涉及谁可用独立about:[人物ID]，它不赋予本人或他人知情，不能据此转成人物经历卡。个人部分使用已知人物ID。背景包含过去经历时按history保留，不把性格评价补造成经历。')
    result = result.replace('actor:人物ID或null,category:', 'actor:人物ID或null,about:[描述涉及的人物ID]（可省）,category:')
    return result
