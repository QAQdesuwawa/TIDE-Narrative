"""Typed multi-view recall and chain-frontier search, without semantic commits."""
import json
from math import log,isfinite
from collections import Counter
from .role_retrieval import query_views,grams
from .process_workflow import process_components


def _text(value):
    return value if isinstance(value,str) else json.dumps(value,ensure_ascii=False,sort_keys=True) if value else ''


def views(loop,sid):
    scope=loop.scopes[sid];metadata=scope['metadata'];version=json.loads(sid)[0]
    layer=scope['layer'];phase_ids=[];members=[]
    if layer=='scene':
        phase_ids=metadata.get('environment_refs',[])
        members=[loop.index.get(version,'event',m) for m in metadata.get('member_ids',[])]
    elif layer=='event':
        members=[metadata];phase_ids=[p['phase'] for p in metadata.get('time_context',[]) if p.get('phase')]
    elif layer=='environment':
        phase_ids=[metadata['phase']['id']]
    accounts=[];environments=[]
    for pid in dict.fromkeys(phase_ids):
        try:p=loop.index.get(version,'environment',pid)['phase']
        except KeyError:continue
        if p.get('account'):accounts.append(_text(p['account']))
        if p.get('environment'):environments.append(_text(p['environment']))
    actors=[]
    for m in members:
        role=m.get('role_source',{})
        if role.get('surface') and not role.get('system_only'):actors.append(role['surface'])
        for r in m.get('objects',[]):
            if r.get('surface'):actors.append(r['surface'])
    return dict(process='\n'.join(dict.fromkeys(accounts)) if layer in ('scene','environment') and accounts else scope['content'],
                environment='\n'.join(dict.fromkeys(environments)),
                actors=' '.join(sorted(set(actors))),local=scope['content'])


def fuse(target,candidates,semantic):
    """One vote per independent route; local windows contribute max, not sum."""
    weights=dict(process=1.,environment=.7,actors=.35,local=1.,specific_text=.6)
    scores={};evidence={sid:{} for sid in candidates};seen_views=set()
    for route in ('process','environment','actors','local'):
        query=target[route];docs={sid:v[route] for sid,v in candidates.items() if v[route]}
        if not query or not docs:continue
        queries=query_views(query) if route=='local' else [query]
        signature=(tuple(dict.fromkeys(queries)),tuple(sorted(docs.items())))
        if signature in seen_views:continue
        seen_views.add(signature)
        raw={sid:-1. for sid in docs}
        for q in dict.fromkeys(queries):
            result=semantic.search(q,docs)
            if result.status!='complete' or set(result.scores)!=set(docs) or any(not isfinite(x) for x in result.scores.values()):
                raise ValueError('incomplete typed retrieval')
            for sid,score in result.scores.items():raw[sid]=max(raw[sid],score)
        # Equal scores carry no discriminating ranking signal.
        if len(set(raw.values()))>1 or len(raw)==1:scores[route]=raw
    docgrams={sid:grams(v['local']) for sid,v in candidates.items()}
    df=Counter(g for gs in docgrams.values() for g in gs);n=len(candidates)
    rarity={g:log((n+1)/(count+1)) for g,count in df.items()}
    raw={}
    for sid,gs in docgrams.items():
        overlaps=[]
        for q in query_views(target['local']):
            qg=grams(q);den=sum(rarity.get(g,log(n+1)) for g in qg)
            overlaps.append(sum(rarity.get(g,0) for g in gs&qg)/den if den else 0.)
        raw[sid]=max(overlaps,default=0.)
    if any(raw.values()):scores['specific_text']=raw
    totals={sid:0. for sid in candidates}
    for route,raw in scores.items():
        for sid,score in raw.items():
            rank=1+sum(v>score for v in raw.values())
            contribution=weights[route]/(10+rank)
            totals[sid]+=contribution
            evidence[sid][route]=dict(score=score,rank=rank,contribution=contribution)
    return [dict(id=sid,score=totals[sid],routes=evidence[sid]) for sid in sorted(candidates,key=lambda s:(-totals[s],s))]


def prepare(loop,task):
    """Rank only typed endpoints; internal confirmed paths stay behind tools."""
    target=task['target'];layer=task.get('retrieval_layer',loop.scopes[target]['layer'])
    allowed=set(task.get('candidate_versions',task.get('prior_versions',loop.versions)))
    candidates={sid for sid,s in loop.scopes.items() if s['layer']==layer and json.loads(sid)[0] in allowed and sid!=target}
    frontier_receipts=[]
    if layer=='scene':
        for component in process_components(loop):
            members=set(component['scene_ids']);edges=component['edges']
            incoming={e['later'] for e in edges};outgoing={e['earlier'] for e in edges}
            boundary=(members-incoming)|(members-outgoing)
            if len(members)>1 and boundary:
                candidates-=members-boundary
                frontier_receipts.append(dict(component=component['id'],size=len(members),
                    boundary=sorted(boundary),internal_count=len(members-boundary),expand_tool='navigate'))
            # Already connected targets need no proposed internal re-link.
            if target in members:candidates-=members
    candidates=sorted(candidates)
    ranked=fuse(views(loop,target),{sid:views(loop,sid) for sid in candidates},loop.semantic) if candidates else []
    loop.bind_ranked_candidates(task,[r['id'] for r in ranked],origin='typed_multiroute_v1',page_size=3)
    return dict(target=target,layer=layer,ranked=ranked,chain_frontiers=frontier_receipts,
                candidate_count=len(ranked),establishes_relations=False)
