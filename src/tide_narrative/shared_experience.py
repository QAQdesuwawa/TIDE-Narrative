"""Shared interaction order, actor-specific acquisition. No global knowledge union."""
from copy import deepcopy

def validate_shared(claims,materials,revoked):
    for key,c in claims.items():
        if key in revoked:continue
        v=c['value']
        if c['kind']=='interaction':
            if not v.get('participants') or len(set(v['participants']))!=len(v['participants']):raise ValueError('interaction participants')
            phases=v.get('phases',[]);ids=[p['id'] for p in phases]
            if not ids or len(ids)!=len(set(ids)):raise ValueError('interaction phase identity')
            seen=set()
            for p in phases:
                if not p['materials'] or any(m not in materials or m in seen for m in p['materials']):raise ValueError('phase materials')
                seen.update(p['materials'])
            for a,b in v.get('before',[]):
                if a not in ids or b not in ids or a==b:raise ValueError('phase order')
        if c['kind']=='knowledge' and 'interaction' in v:
            target=claims.get(v['interaction'])
            # Existing dependents of a revoked interaction become needs_review.
            if v['interaction'] in revoked:continue
            if not target or target['kind']!='interaction':raise ValueError('interaction binding')
            if v.get('phase') not in {p['id'] for p in target['value']['phases']}:raise ValueError('knowledge phase')

def experiences(ledger,actor,known_through):
    from .interpretation import project
    view=project(ledger);groups={}
    from .entities import actor_id
    selected=actor_id(actor,view['claims'])
    for key,c in view['active'].items():
        v=c['value']
        if c['kind'] not in {'knowledge','experience'} or actor_id(v.get('actor'),view['claims'])!=selected or v.get('status','known')!='known' or v['at'] not in known_through or 'interaction' not in v:continue
        root=view['continuity']['roots'][v['interaction']]
        group=groups.setdefault(root,dict(interaction=root,phases={},before=[]))
        group['phases'].setdefault(v['phase'],[]).append(dict(claim=key,at=v['at'],acquisition=v.get('acquisition','未说明'),delivered=deepcopy(v['delivered'])))
    for key,g in groups.items():
        edges=view['continuity']['interactions'][key]['before'];reach=set(map(tuple,edges))
        changed=True
        while changed:
            more={(a,d) for a,b in reach for c,d in reach if b==c}-reach
            changed=bool(more);reach.update(more)
        # Only known phases, no hidden phase labels, names, psychology or source bodies.
        g['before']=[list(e) for e in sorted(reach) if all(p in g['phases'] for p in e)]
    return dict(actor=actor,revision=view['revision'],interactions=list(groups.values()))
