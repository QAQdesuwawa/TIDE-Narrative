"""One episode, recipient-specific contributions; source archive stays separate."""
from copy import deepcopy

SYSTEM = '''你是故事外的经历材料核对员，不扮演角色、不重新整理整段故事。
同一经历包含多个角色的往来。tasks每项observer是待组装的角色，parts列出需要你判断的他人内容；该角色自己的言行思想已由本地保留，不要重复返回。你只决定他人内容中该角色实际获得的范围，不能只按说话主体筛选，也不能把所有在场者都设为知情。阅读连续原文及交流进展，保持提议、回应与变化；说给谁与回应谁不是同一关系。
返回JSON {"任务键":{"部分ID":{"mode":"heard/seen/both/read/unestablished","selection":"full/excerpts/none","excerpts":[{"text":"原文连续片段","content":"该角色获得的保义内容"}]}}}，每个指定部分一次。
full仅用于expressed正文确实完整可获得时，excerpts=[]；复用该部分content，不交付原文证据全文。inner/context/uncertain不能full。excerpts用于只获得部分内容，尤其私人思考中附带的外显动作；只选实际可获得的原文范围，content仅表达该范围，用{{实体ID}}指参与者，系统真名不当角色称呼，引语原话保真。原文跨度本地定位，不填编号或位置。没有依据获得时mode=unestablished,selection=none,excerpts=[]；这不代表该角色不知道。
heard是听到，seen是看到，both是同段同时有视听，read是故事内阅读。旁人看出思索表现不等于获知具体思想；不能把私人盘算、具体回想、作者背景夹带给旁人。语气动作可以随整次交互保留，不逐个词生成项目。不因看见动作就获得它的内心解释。
text和系统原文仅供分析及出处核对，不是直接人物记忆。人物陈述仍是说法，不自动成为事实。只输出获取选择，不生成角色口吻、整段新记忆或解释。'''


def packet(source, materials):
    tasks = {}; index = {}; order = {}
    for e in materials['experiences']:
        for i, part in enumerate(e['parts']):
            index[part['id']] = dict(part, episode=e['id'])
            order[part['id']] = i
    for n, entity in enumerate(source['entities'], 1):
        tasks[f'observer_{n}'] = dict(observer=entity['id'], parts=[pid for pid,p in index.items() if p['actor'] != entity['id']])
    return dict(schema='episode-views-v1', tasks=tasks, parts=index, order=order,
                source_units=source['units'], entities=source['entities'])


def accept(p, answer):
    if not isinstance(answer, dict) or set(answer) != set(p['tasks']):
        raise ValueError('view task coverage')
    views = {}; audit = []; unresolved = []
    for key, task in p['tasks'].items():
        rows = answer[key]; observer = task['observer']; selected = {}
        if not isinstance(rows, dict) or set(rows) != set(task['parts']):
            raise ValueError('view part coverage')
        for pid, part in p['parts'].items():
            if part['actor'] == observer:
                selected[pid] = dict(part=pid, actor=observer, acquisition='own', content=part['content'])
        for pid, row in rows.items():
            part = p['parts'][pid]
            if set(row) != {'mode','selection','excerpts'} or not isinstance(row['excerpts'],list):
                raise ValueError('view decision shape')
            mode = row['mode']; selection = row['selection']
            if mode not in {'heard','seen','both','read','unestablished'}:
                raise ValueError('view acquisition mode')
            if selection == 'none':
                if mode != 'unestablished' or row['excerpts']:raise ValueError('view none')
                unresolved.append(dict(observer=observer,part=pid));continue
            if mode == 'unestablished':raise ValueError('view missing acquisition')
            if selection == 'full':
                if part['kind'] != 'expressed' or row['excerpts']:raise ValueError('non expressed full delivery')
                content = part['content']
                audit.append(dict(observer=observer,part=pid,selection='full',source_refs=deepcopy(part['source_refs'])))
            elif selection == 'excerpts':
                if not row['excerpts']:raise ValueError('empty excerpts')
                spans = []
                for excerpt in row['excerpts']:
                    if set(excerpt) != {'text','content'} or not all(isinstance(v,str) and v.strip() for v in excerpt.values()):raise ValueError('excerpt shape')
                    matches = []
                    for ref in part['source_refs']:
                        start = 0
                        while (at := ref['quote'].find(excerpt['text'],start)) >= 0:
                            matches.append(dict(source=ref['source'],start=ref['start']+at,end=ref['start']+at+len(excerpt['text'])))
                            start=at+1
                    unique = {(m['source'],m['start'],m['end']):m for m in matches}
                    if len(unique)!=1:raise ValueError('excerpt source unresolved')
                    span=next(iter(unique.values()))
                    spans.append((span['start'],excerpt['content']))
                    audit.append(dict(observer=observer,part=pid,selection='excerpt',text=excerpt['text'],source_ref=span))
                content='\n'.join(c for _,c in sorted(spans))
            else:raise ValueError('view selection')
            selected[pid]=dict(part=pid,actor=part['actor'],acquisition=mode,content=content)
        episodes = {}
        for pid in p['parts']:  # immutable episode progress, not response dictionary order
            if pid in selected:
                episodes.setdefault(p['parts'][pid]['episode'],[]).append(selected[pid])
        views[observer]=[dict(episode=e,contributions=items) for e,items in episodes.items()]
    return dict(schema=p['schema'],status='candidate',views=views,audit=audit,unestablished=unresolved)
