"""Append-only scene/interaction continuations and explicit event restatements."""
from copy import deepcopy

def assemble(active):
    roots={};interactions={};scenes={};events={}
    for key,c in active.items():
        v=c['value'];kind=c['kind']
        if kind in {'interaction','scene'}:
            root=roots.get(v.get('extends'),key);roots[key]=root
            table=interactions if kind=='interaction' else scenes
            if root not in table:table[root]=deepcopy(v)
            else:
                fields=('phases','before') if kind=='interaction' else ('materials',)
                for f in fields:table[root].setdefault(f,[]).extend(deepcopy(v.get(f,[])))
                table[root]['participants']=list(dict.fromkeys(table[root].get('participants',[])+v.get('participants',[])))
                if 'status' in v:table[root]['status']=v['status']
            table[root]['latest']=key
        if kind=='restatement':events[v['from']]=v['to']
    for start in events:
        seen={start};target=events[start]
        while target in events:
            if target in seen:raise ValueError('restatement cycle')
            seen.add(target);target=events[target]
        events[start]=target
    return dict(roots=roots,interactions=interactions,scenes=scenes,events=events)

def validate(prior,new,materials,revoked):
    active={k:c for k,c in prior['active'].items() if k not in revoked}
    active.update(new)
    for key,c in new.items():
        v=c['value'];kind=c['kind']
        if 'extends' in v:
            old=prior['active'].get(v['extends'])
            if kind not in {'scene','interaction'} or not old or old['kind']!=kind or v['extends'] in revoked:raise ValueError('continuation target')
        if 'scene' in v and (v['scene'] not in active or active[v['scene']]['kind']!='scene'):raise ValueError('scene target')
        if kind=='scene':
            if v.get('status') not in {'ongoing','ended','unknown'} or not v.get('materials') or any(m not in materials for m in v['materials']):raise ValueError('scene contract')
        if kind=='restatement':
            if v.get('from') not in materials or v.get('to') not in materials or v['from']==v['to']:raise ValueError('restatement target')
    # Already dependent claims are removed by project on revocation; validate new
    # bindings, and all effective interactions whose roots remain active.
    filtered={k:c for k,c in active.items() if not any(c['value'].get(f) in revoked for f in ('extends','interaction','scene'))}
    merged=assemble(filtered)
    from .shared_experience import validate_shared
    effective={k:dict(kind='interaction',value=v) for k,v in merged['interactions'].items()}
    for key,c in new.items():
        if c['kind'] in {'knowledge','experience'} and c['value'].get('interaction'):
            v=deepcopy(c['value']);target=v['interaction']
            if target not in merged['roots']:raise ValueError('interaction binding')
            root=merged['roots'][target];v['interaction']=root
            effective[key]=dict(kind='knowledge',value=v)
    validate_shared(effective,materials,set())
