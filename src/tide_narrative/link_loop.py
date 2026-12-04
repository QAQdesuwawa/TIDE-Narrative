"""Resumable evidence acquisition loop. Semantic links remain reviewable proposals."""
from copy import deepcopy
import json
import time
from pathlib import Path
from .pipeline import atomic, digest

VERSION = 'narrative-link-loop-v2'
SYSTEM = '''你是核对叙事案件材料的调查员。这是可继续查材料的任务，不必一次猜完。
你收到任务、章节目录、已读材料和已审阅连接。章节编号是叙述位置，不是所有事件的发生时间。先核对已有证据；不足时用lookups请求目录中的章节，本地会取回原来洗好的材料，下轮继续。可以沿刚找到的指代继续向前找，不必只找一次。只请求与未决问题有关的材料，不为凑齐故事扫描全部章节。没有依据继续查时等待后文。
已读材料正文不改写。每个连接端点必须写material和quote：quote为该材料正文中实际存在、足以定位该人物或事情的连续原句片段。同一材料提到的人可能不同，材料编号不等于人物身份。basis写证明连接所用的材料编号。explanation简述它们如何支持该连接及限制，不填整段思考过程。
kind可用same_referent（两种指代为同一对象，无方向）、continues（同一过程从早到晚）、time_before（实际发生早者到晚者）、clarifies（旧疑问到后来补足）、grounds（正文明确将先前经历作为后来判断或选择的依据，从先前依据指向后来判断；不能只凭相邻或相似）、conflicts（有关同一事情且不能由时间变化解释的冲突）。相似现象不等于同一过程；听说时间不等于发生时间；姓名后来确定不等于角色当时就知道。判断只针对quote指向的事情，不移动整条混有回忆的材料。
links只是本轮有根据的新连接提案，不重复已审阅连接，不输出自己认为不成立的连接。candidate_connections是先前模型尚未确认的提案，可以纠正，不能当证据。不能确认时写open_questions。已审阅连接或旧提案都可能被新证据挑战，用challenges列connection_id、basis、explanation，不悄悄覆盖。发现解释了一部分，余下仍放open_questions。没有操作的数组留空，不需要填写空编号占位项。
status：investigate表示需要查材料，wait表示目前无法确定、等新材料，proposed表示本任务已有可审阅结论。proposed不是本地自动确认。lookups非空时用investigate；确定不了就wait，允许links为空。
返回JSON：{"status":"investigate|wait|proposed","lookups":[{"chapters":[章号],"reason":"需要核对什么"}],"links":[{"kind":"same_referent","from":{"material":"编号","quote":"原句片段"},"to":{"material":"编号","quote":"原句片段"},"basis":["编号"],"explanation":"简短可核对依据"}],"challenges":[{"connection_id":"已审阅连接编号","basis":["编号"],"explanation":"新证据的冲突"}],"open_questions":["尚未确定的具体问题"],"assessment":"本次查明了什么，还缺什么"}。'''


def normalize(data):
    """Empty operation placeholders carry no target or evidence; preserve raw separately."""
    data = deepcopy(data); changes = []
    if isinstance(data, dict) and isinstance(data.get('challenges'), list):
        kept = []
        for i, item in enumerate(data['challenges']):
            if (isinstance(item, dict) and set(item) == {'connection_id', 'basis', 'explanation'}
                    and item['connection_id'] == '' and item['basis'] == []
                    and isinstance(item['explanation'], str)):
                changes.append({'field': f'challenges[{i}]', 'operation': 'empty_target_and_evidence_noop'})
            else:
                kept.append(item)
        data['challenges'] = kept
    return data, changes


def validate(data, payload):
    fields = {'status', 'lookups', 'links', 'challenges', 'open_questions', 'assessment'}
    if not isinstance(data, dict) or set(data) != fields:
        raise ValueError('loop fields')
    if data['status'] not in {'investigate', 'wait', 'proposed'}:
        raise ValueError('loop status')
    for k in ('lookups', 'links', 'challenges', 'open_questions'):
        if not isinstance(data[k], list): raise ValueError('loop list')
    def text(v):
        if not isinstance(v, str) or not v.strip(): raise ValueError('empty text')
    text(data['assessment'])
    for q in data['open_questions']: text(q)
    available = {m['id']: m for c in payload['chapters'] for m in c['materials']}
    catalogue = {c['chapter'] for c in payload['catalogue']}
    reviewed = {c['id'] for c in payload['reviewed_connections']} | {c['id'] for c in payload.get('candidate_connections', [])}
    def refs(xs):
        if not isinstance(xs, list) or not xs or any(x not in available for x in xs):
            raise ValueError('unread evidence')
    for lookup in data['lookups']:
        if set(lookup) != {'chapters', 'reason'}: raise ValueError('lookup fields')
        if not isinstance(lookup['chapters'], list) or not lookup['chapters'] or any(type(n) is not int or n not in catalogue for n in lookup['chapters']):
            raise ValueError('unavailable chapter')
        text(lookup['reason'])
    if data['lookups'] and data['status'] != 'investigate': raise ValueError('lookup status')
    for link in data['links']:
        if set(link) != {'kind', 'from', 'to', 'basis', 'explanation'}: raise ValueError('link fields')
        if link['kind'] not in {'same_referent', 'continues', 'time_before', 'clarifies', 'grounds', 'conflicts'}: raise ValueError('link kind')
        refs(link['basis']); text(link['explanation'])
        for end in ('from', 'to'):
            v = link[end]
            if set(v) != {'material', 'quote'}: raise ValueError('endpoint fields')
            refs([v['material']]); text(v['quote'])
            if v['quote'] not in available[v['material']]['content']: raise ValueError('quote not in material')
        if link['from'] == link['to']: raise ValueError('self link')
    for challenge in data['challenges']:
        if set(challenge) != {'connection_id', 'basis', 'explanation'} or challenge['connection_id'] not in reviewed:
            raise ValueError('challenge reference')
        refs(challenge['basis']); text(challenge['explanation'])
    return deepcopy(data)


def run_task(chapters, output, question, seeds, complete, *, max_calls=3, reviewed=(), candidates=()):
    """Resume a task; a changed source/catalogue/review version wakes dormant work.

    The caller supplies the visible corpus horizon. No silent future lookup.
    Budgets pause work; they never discard candidates or mark it solved.
    """
    output = Path(output); output.mkdir(parents=True, exist_ok=True)
    corpus = {c['chapter']: c for c in chapters}
    if not set(seeds) <= set(corpus): raise ValueError('seed unavailable')
    if any(r.get('review') != 'accepted' for r in reviewed):
        raise ValueError('unreviewed connection cannot be reused as accepted')
    if any(r.get('review') != 'unreviewed' for r in candidates): raise ValueError('candidate review state')
    source_version = digest([chapters, reviewed, candidates])
    identity = digest([VERSION, SYSTEM, question])
    state_file = output/'state.json'
    if state_file.exists():
        state = json.loads(state_file.read_text(encoding='utf-8'))
        if state['identity'] != identity: raise ValueError('changed task identity')
    else:
        state = {'identity': identity, 'seen': [], 'status': 'ready', 'turns': [],
                 'proposals': deepcopy(list(candidates)), 'open_questions': [question], 'challenges': []}
    changed = state.get('source_version') != source_version
    additions = set(seeds) - set(state['seen'])
    if not changed and not additions and state['status'] in {'waiting', 'proposed', 'needs_review'}:
        return {**deepcopy(state), 'new_calls': 0}
    material_chapter = {m['id']: c['chapter'] for c in chapters for m in c['materials']}
    review_refs = {r for link in [*reviewed, *state['proposals']] for r in [*link['basis'], link['from']['material'], link['to']['material']]}
    if not review_refs <= set(material_chapter): raise ValueError('review source unavailable')
    state['seen'] = sorted(set(state['seen']) | set(seeds) | {material_chapter[r] for r in review_refs})
    if not set(state['seen']) <= set(corpus): raise ValueError('previously read chapter removed')
    state['source_version'] = source_version
    calls = 0
    while True:
        payload = {'task': question,
                   'catalogue': [{'chapter': c['chapter'], 'title': c['title']} for c in chapters],
                   'chapters': [corpus[n] for n in state['seen']],
                   'reviewed_connections': list(reviewed),
                   'candidate_connections': state['proposals'],
                   'previous_assessment': state.get('assessment'),
                   'open_questions': state['open_questions']}
        request = {'model': 'deepseek-flash', 'thinking': {'type': 'disabled'},
                   'messages': [{'role': 'system', 'content': SYSTEM},
                                {'role': 'user', 'content': json.dumps(payload, ensure_ascii=False, separators=(',', ':'))}],
                   'response_format': {'type': 'json_object'}, 'max_tokens': 5000}
        fingerprint = digest(request)
        folder = output/'calls'/fingerprint
        # Resume after a response was persisted but before the state commit.
        if not (folder/'response.json').exists() and calls >= max_calls:
            state['status'] = 'budget_paused'; break
        folder.mkdir(parents=True, exist_ok=True); atomic(folder/'request.json', request)
        if (folder/'response.json').exists():
            wire = json.loads((folder/'response.json').read_text(encoding='utf-8'))
        else:
            started = time.monotonic(); wire = complete(request); calls += 1
            atomic(folder/'response.json', wire)
            atomic(folder/'timing.json', {'seconds': time.monotonic()-started})
        try:
            if wire['choices'][0].get('finish_reason') not in ('stop', None): raise ValueError('truncated')
            normalized, changes = normalize(json.loads(wire['choices'][0]['message']['content']))
            data = validate(normalized, payload)
        except (ValueError, KeyError, TypeError, IndexError) as exc:
            atomic(folder/'error.json', {'error': str(exc)})
            state['status'] = 'invalid_response'; atomic(state_file, state); raise
        atomic(folder/'validated.json', data)
        if changes: atomic(folder/'normalization.json', changes)
        if (folder/'error.json').exists():
            atomic(folder/'previous-error.json', json.loads((folder/'error.json').read_text(encoding='utf-8')))
            (folder/'error.json').unlink()
        state['turns'].append({'fingerprint': fingerprint, 'seen': list(state['seen']),
                               'usage': wire.get('usage', {}), 'status': data['status']})
        for link in data['links']:
            proposal = {'id': 'l-'+digest(link)[:16], **link, 'review': 'unreviewed'}
            if not any(p['id'] == proposal['id'] for p in state['proposals']): state['proposals'].append(proposal)
        state['challenges'].extend(data['challenges'])
        # Model omission is not a reviewed resolution. Retain the question history.
        state['open_questions'] = list(dict.fromkeys(state['open_questions'] + data['open_questions']))
        state['current_model_questions'] = data['open_questions']
        state['assessment'] = data['assessment']
        requested = {n for lookup in data['lookups'] for n in lookup['chapters']}
        unseen = requested - set(state['seen'])
        if data['challenges']:
            state['status'] = 'needs_review'
        elif unseen:
            state['seen'] = sorted(set(state['seen']) | unseen); state['status'] = 'ready'
        elif data['status'] == 'proposed':
            state['status'] = 'proposed'
        else:
            state['status'] = 'waiting'
        atomic(state_file, state)
        if state['status'] != 'ready': break
    atomic(state_file, state)
    return {**deepcopy(state), 'new_calls': calls}


def review_connection(state, proposal_id, *, accepted, reviewer, reason):
    """Explicit review record; preserves proposals and never rewrites raw materials."""
    if not reviewer.strip() or not reason.strip(): raise ValueError('review attribution required')
    proposal = next(p for p in state['proposals'] if p['id'] == proposal_id)
    return {**deepcopy(proposal), 'review': 'accepted' if accepted else 'rejected',
            'reviewer': reviewer, 'reason': reason}
