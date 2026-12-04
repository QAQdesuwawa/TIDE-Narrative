"""Receipt-backed bounded context lookup; no semantic edge creation or delivery."""
from collections import deque


def retrieve(seeds, scores, edges, *, allowed, max_items=6, max_hops=2):
    if max_items < 1 or max_hops < 0:
        raise ValueError('invalid navigation budget')
    eligible = set(allowed) & set(scores)
    incoming = {k: [] for k in eligible}
    outgoing = {k: [] for k in eligible}
    for e in edges:
        a, b = e['earlier'], e['later']
        if a not in eligible or b not in eligible or a == b:
            continue
        incoming[b].append((a, e))
        outgoing[a].append((b, e))
    selected = []
    paths = {}
    for seed in seeds:
        if seed in eligible and seed not in paths and len(selected) < max_items:
            selected.append(seed); paths[seed] = dict(seed=seed, steps=[])
    base = list(selected)
    queues = {}
    for seed in base:
        todo = deque([(seed, [])]); visited = {seed}; candidates = []
        while todo:
            node, path = todo.popleft()
            if len(path) >= max_hops:
                continue
            # Existing direction, not a new time/causality judgment.
            choices = [(n,e,'incoming') for n,e in incoming[node]] + [(n,e,'outgoing') for n,e in outgoing[node]]
            choices.sort(key=lambda x: (x[2]!='incoming', -scores[x[0]], x[0], x[1]['id']))
            for other, edge, direction in choices:
                if other in visited:
                    continue
                visited.add(other)
                steps = path + [dict(edge_id=edge['id'], relation=edge['relation'],
                    authority=edge.get('authority'),
                    direction=direction, from_id=node, to_id=other)]
                candidates.append((other, steps)); todo.append((other, steps))
        queues[seed] = deque(candidates)
    # Each seed gets one context opportunity per pass; chains cannot monopolize it.
    while len(selected) < max_items:
        progress = False
        for seed in base:
            queue = queues[seed]
            while queue and queue[0][0] in paths:
                queue.popleft()
            if queue and len(selected) < max_items:
                other, steps = queue.popleft()
                selected.append(other); paths[other] = dict(seed=seed, steps=steps)
                progress = True
        if not progress:
            break
    return dict(ids=selected, paths=paths, eligible_count=len(eligible),
        unselected_count=len(eligible)-len(selected), max_hops=max_hops,
        order='seed_and_navigation_order_not_story_time',
        authority='system_retrieval_candidates_only', creates_relations=False,
        character_delivery=False, unselected_is_irrelevant=False)


def chain_catalog(ids, edges):
    """ID-only process groups; a connected group is not itself one causal edge."""
    neighbors={k:set() for k in ids}
    for e in edges:
        a,b=e['earlier'],e['later']
        if a in neighbors and b in neighbors and e['relation'] in ('after','continues'):
            neighbors[a].add(b);neighbors[b].add(a)
    seen=set();groups=[]
    for start in sorted(neighbors):
        if start in seen:continue
        todo=[start];seen.add(start)
        for node in todo:
            for other in sorted(neighbors[node]-seen):seen.add(other);todo.append(other)
        groups.append(dict(members=todo,edge_ids=[e['id'] for e in edges
            if e['earlier'] in todo and e['later'] in todo],
            body_included=False,authority='existing_process_connections'))
    return groups


def source_navigation(package, eligible):
    """Use explicit source pointers without asserting occurrence order."""
    import json
    from .scene_linking import key
    result=[]
    for sid in sorted(eligible):
        scope=package['endpoints'][sid]
        if scope['layer']!='environment':continue
        phase=scope['metadata']['phase']
        if phase.get('relation_to_previous')!='unknown' or not phase.get('previous'):continue
        previous=key(json.loads(sid)[0],'environment',phase['previous'])
        if previous not in eligible or previous==sid:continue
        result.append(dict(id='source-navigation:'+sid,earlier=previous,later=sid,
            relation='source_previous_pointer',authority='stored_navigation_not_temporal_or_causal'))
    return result
