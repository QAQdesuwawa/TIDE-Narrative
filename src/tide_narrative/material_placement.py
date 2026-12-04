"""Material-local views of existing constraints; no new semantic connections."""
import json
from copy import deepcopy

TEMPORAL = {'after', 'continues'}
LAYERS = {'world', 'environment', 'scene', 'event'}


def build(scopes, edges):
    records = {}
    for sid, scope in scopes.items():
        if scope['layer'] not in LAYERS:
            continue
        meta = scope.get('metadata', {})
        records[sid] = dict(layer=scope['layer'], parent_ids=[], conditions=[],
                            must_follow=[], must_precede=[], overlaps=[], associations=[],
                            source_refs=deepcopy(scope.get('source_refs', [])),
                            reported_time={k: deepcopy(meta[k]) for k in
                                ('placement', 'previous', 'relation_to_previous', 'time_context',
                                 'temporal_notes', 'time_notes', 'phase') if k in meta})
    for sid, scope in scopes.items():
        if scope['layer'] != 'scene':
            continue
        version = json.loads(sid)[0]
        for member in scope.get('metadata', {}).get('member_ids', []):
            event = json.dumps([version, 'event', member], ensure_ascii=False)
            if event in records:
                records[event]['parent_ids'].append(sid)
    constraints = {}
    for edge in edges:
        a, b = edge['earlier'], edge['later']
        if a not in records or b not in records:
            continue
        rid = edge['id']
        constraints[rid] = deepcopy(edge)
        for sid in (a, b):
            if rid not in records[sid]['conditions']:
                records[sid]['conditions'].append(rid)
        if edge['relation'] in TEMPORAL:
            records[b]['must_follow'].append(a)
            records[a]['must_precede'].append(b)
        elif edge['relation'] == 'overlaps':
            records[a]['overlaps'].append(b)
            records[b]['overlaps'].append(a)
        else:
            records[a]['associations'].append(b)
            records[b]['associations'].append(a)
    for sid, row in records.items():
        inherited = {rid for p in row['parent_ids'] for rid in records[p]['conditions']}
        row['inherited_conditions'] = sorted(inherited)
        ids = set(row['conditions']) | inherited
        temporal = [rid for rid in ids if constraints[rid]['relation'] in TEMPORAL]
        row['state'] = 'constrained' if temporal else 'unordered'
        for k in ('parent_ids', 'conditions', 'must_follow', 'must_precede', 'overlaps', 'associations'):
            row[k] = sorted(set(row[k]))
    return dict(schema='material-placement-v1', materials=records, constraints=constraints,
                authority='read_view_of_existing_evidence_not_new_connections',
                semantics='unordered retains all reported conditions; compatible positions are not confirmed positions')


def check_position(view, fragment, *, after=None, before=None):
    """Test a proposed slot. Compatibility alone never authorizes a connection."""
    materials = view['materials']
    if fragment not in materials or any(x is not None and x not in materials for x in (after, before)):
        raise KeyError('position endpoint outside material view')
    children = {}
    for sid, row in materials.items():
        for parent in row['parent_ids']:
            children.setdefault(parent, []).append(sid)
    def endpoints(sid):
        return [sid] + children.get(sid, [])
    graph = {}
    for edge in view['constraints'].values():
        if edge['relation'] in TEMPORAL:
            for a in endpoints(edge['earlier']):
                for b in endpoints(edge['later']):
                    if a != b:
                        graph.setdefault(a, []).append((b, edge['id']))
    def path(start, target):
        todo = [(start, [])]; seen = {start}
        for node, receipts in todo:
            if node == target:
                return receipts
            for nxt, rid in graph.get(node, []):
                if nxt not in seen:
                    seen.add(nxt); todo.append((nxt, receipts + [rid]))
        return None
    proposed = ([(after, fragment)] if after is not None else []) + ([(fragment, before)] if before is not None else [])
    for a, b in proposed:
        for left in endpoints(a):
            for right in endpoints(b):
                conflict = path(right, left)
                if conflict is not None:
                    return dict(status='conflicts', committed=False, conflict_receipts=conflict,
                                proposed=[a, b])
                graph.setdefault(left, []).append((right, 'proposed_position'))
    return dict(status='compatible' if proposed else 'unspecified', committed=False,
                semantic_placement_confirmed=False,
                meaning='does not contradict stored precedence; evidence still needed to commit')
