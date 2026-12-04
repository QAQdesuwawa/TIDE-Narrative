"""Versioned, reversible identity reuse. No semantic decisions are made here."""
from copy import deepcopy
from .pipeline import digest
from .coreference import quote_locations


def mention(records, material, quote, kind, location=None):
    locations = quote_locations(records[material], quote)
    if location is None:
        if len(locations) != 1:
            raise ValueError('choose exact source location')
        location = locations[0]
    if location not in locations or kind not in {'person', 'object', 'event'}:
        raise ValueError('mention provenance')
    value = dict(material=material, quote=quote, kind=kind, location=location,
                 version=digest(records[material]))
    return dict(value, id='m-'+digest(value)[:24])


def decision(left, right, relation, basis, records, reviewer):
    """Explicit acceptance boundary, not called by model-output validation."""
    if relation not in {'same', 'different', 'unknown'} or not reviewer or not basis:
        raise ValueError('review required')
    if left['id'] == right['id'] or left['kind'] != right['kind']:
        raise ValueError('pair endpoints')
    for m in (left, right):
        if mention(records, m['material'], m['quote'], m['kind'], m['location']) != m:
            raise ValueError('stale or altered endpoint')
    evidence = {k: digest(records[k]) for k in set(basis) | {left['material'], right['material']}}
    value = dict(left=deepcopy(left), right=deepcopy(right), relation=relation,
                 evidence=evidence, reviewer=reviewer)
    return dict(value, id='d-'+digest(value)[:24])


def snapshot(records, ledger):
    revoked = {e['retract'] for e in ledger if 'retract' in e}
    active, stale = [], []
    for e in ledger:
        if 'retract' in e:
            continue
        valid = e['id'] not in revoked and all(k in records and digest(records[k]) == v
                    for k, v in e['evidence'].items())
        (active if valid else stale).append(e)
    members = {m['id']: m for e in active for m in (e['left'], e['right'])}
    parent = {m: m for m in members}
    def root(m):
        while parent[m] != m:
            m = parent[m]
        return m
    for e in active:
        if e['relation'] == 'same':
            a, b = root(e['left']['id']), root(e['right']['id'])
            parent[max(a, b)] = min(a, b)
    groups = {}
    for mid, m in members.items():
        groups.setdefault(root(mid), []).append(m)
    conflicts = {root(e['left']['id']) for e in active if e['relation'] == 'different'
                 and root(e['left']['id']) == root(e['right']['id'])}
    return dict(groups=groups, membership={m: root(m) for m in members},
                conflicts=sorted(conflicts), active=active, stale=[e['id'] for e in stale])


def plan(target, candidates, records, ledger, evidence_ids):
    """Known endpoint reuses proof; new endpoint compares once per valid group."""
    for m in [target, *candidates]:
        if m['version'] != digest(records[m['material']]):
            raise ValueError('stale mention; relocate against current source')
    state = snapshot(records, ledger)
    membership = state['membership']; groups = state['groups']
    group = membership.get(target['id'])
    if group in state['conflicts']:
        return dict(status='conflict', pairs=[], reuse=None)
    if group and len(groups[group]) > 1:
        proof = [e for e in state['active'] if e['relation'] == 'same'
                 and membership[e['left']['id']] == group]
        return dict(status='reuse', pairs=[], reuse=dict(members=groups[group], proof=proof))
    grouped = {}
    for m in candidates:
        if m['id'] == target['id'] or m['kind'] != target['kind']:
            continue
        key = membership.get(m['id'], m['id'])
        if key in state['conflicts']:
            # A disputed group must not propagate equivalence.
            key = m['id']
            grouped[key] = [m]
        else:
            grouped[key] = groups.get(key, [m])
    pairs, cached = [], []
    evidence = {k: digest(records[k]) for k in evidence_ids}
    for key, ms in grouped.items():
        mids = {m['id'] for m in ms}
        prior = [e for e in state['active'] if
                 (e['left']['id'] == target['id'] and e['right']['id'] in mids) or
                 (e['right']['id'] == target['id'] and e['left']['id'] in mids)]
        reusable = [e for e in prior if e['relation'] == 'different' or
                    (e['relation'] == 'unknown' and e['evidence'] == evidence)]
        if reusable:
            cached.append(dict(candidate=key, decisions=reusable)); continue
        proof = [e for e in state['active'] if e['relation'] == 'same'
                 and e['left']['id'] in mids and e['right']['id'] in mids]
        value = dict(target=target, candidate=ms, evidence=evidence, proof=proof)
        pairs.append(dict(value, id='pair-'+digest(value)[:24]))
    return dict(status='compare' if pairs else 'waiting', pairs=pairs, cached=cached, reuse=None)


def retrieve(records, operation):
    """Read IDs or query clauses (AND inside, OR between). Never identity acceptance."""
    if operation['type'] == 'read':
        ids = operation['ids']
        if any(k not in records for k in ids):
            raise ValueError('unknown material')
    elif operation['type'] == 'search':
        clauses = operation['clauses']
        if not clauses or any(not c or any(not isinstance(t, str) or not t.strip() for t in c) for c in clauses):
            raise ValueError('empty query')
        ids = [k for k, r in records.items() if any(all(t in r['content'] for t in c) for c in clauses)]
    else:
        raise ValueError('retrieval operation')
    return dict(operation=deepcopy(operation), materials={k: deepcopy(records[k]) for k in ids})


COMPARE = '''你是核对叙事材料指代的案件调查员。每个pairs条目只核对target提及与candidate对象是否同指。
candidate可能包含已经确认同指的多条提及及其证明；复用这些连接，不重复证明组内关系。材料是容器，提及才是对象，同一材料可以提到不同对象。判断同指，不判断某个对象的属性是否真实，也不建立时间或因果关系。
对每个pair返回same/different/unknown之一。different只排除这一对，unknown不排除任何对象。依据只能引用本对实际交付的材料。保持原文当时知情，不用后来身份改写旧正文。
需要更多材料时另外提出read或search操作，不把查找要求当作身份结论。read使用材料ID；search使用clauses，组内词同时满足，组间任选。返回JSON：{"decisions":[{"pair":"编号","relation":"unknown","basis":["材料ID"],"reason":"简短依据"}],"operations":[]}。operations条目为{"type":"read","ids":["材料ID"]}或{"type":"search","clauses":[["线索1","线索2"]]}。结果是待审阅提案，不自行宣告已归档。'''


def assemble(target, candidates, records, ledger, evidence_ids):
    ids = set(evidence_ids) | {m['material'] for m in [target, *candidates]}
    preliminary = plan(target, candidates, records, ledger, ids)
    # Group expansion may bring historical members not in retrieval hits.
    ids.update(m['material'] for p in preliminary['pairs'] for m in p['candidate'])
    ids.update(k for p in preliminary['pairs'] for e in p['proof'] for k in e['evidence'])
    result = plan(target, candidates, records, ledger, ids)
    result['materials'] = {k: deepcopy(records[k]) for k in sorted(ids)}
    return result


def validate(data, packet):
    pairs = {p['id']: p for p in packet['pairs']}; seen = set()
    if set(data) != {'decisions', 'operations'}:
        raise ValueError('output fields')
    for d in data['decisions']:
        if set(d) != {'pair', 'relation', 'basis', 'reason'} or d['pair'] not in pairs or d['pair'] in seen:
            raise ValueError('pair coverage')
        seen.add(d['pair'])
        if d['relation'] not in {'same', 'different', 'unknown'} or not d['reason'].strip():
            raise ValueError('judgment')
        if not d['basis'] or any(k not in pairs[d['pair']]['evidence'] for k in d['basis']):
            raise ValueError('evidence outside pair')
    if seen != set(pairs):
        raise ValueError('missing pair')
    for op in data['operations']:
        if op.get('type') == 'read':
            if set(op) != {'type', 'ids'} or not isinstance(op['ids'], list) or any(not isinstance(k, str) or not k for k in op['ids']):
                raise ValueError('read operation')
        elif op.get('type') == 'search' and set(op) == {'type', 'clauses'}:
            retrieve({}, op)
        else:
            raise ValueError('operation fields')
    return deepcopy(data)


def run(target, candidates, records, ledger, evidence_ids, output, complete):
    """v2 model entry: dispatch only unresolved pairs; never auto-accept a proposal."""
    from pathlib import Path
    from .pipeline import atomic
    from .coreference import call_stage
    packet = assemble(target, candidates, records, ledger, evidence_ids)
    directory = Path(output) / digest(packet)
    atomic(directory / 'packet.json', packet)
    if packet['status'] != 'compare':
        result = dict(status=packet['status'], new_calls=0, reuse=packet['reuse'])
    else:
        proposal, usage = call_stage(COMPARE, packet, directory / 'compare', complete,
                                    lambda data: validate(data, packet))
        result = dict(status='proposal', proposal=proposal, **usage)
    atomic(directory / 'result.json', result)
    return result
