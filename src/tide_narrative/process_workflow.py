"""Read-only process components and staged work, never inferred identity/time."""
from copy import deepcopy
import json
from .pipeline import digest

STAGES=('process_seams','local_links','attachments')


def local_batches(tasks,size=4):
    """A transport page, never an event or an assertion of relatedness."""
    if type(size) is not int or size<1:raise ValueError('positive task page size')
    items=list(tasks.items())
    return [dict(items[n:n+size]) for n in range(0,len(items),size)]

def process_components(loop):
    scenes={sid:s for sid,s in loop.scopes.items() if s.get('layer')=='scene'}
    parent={sid:sid for sid in scenes}
    def find(x):
        while parent[x]!=x:x=parent[x]
        return x
    edges=[]
    for edge in loop.confirmed:
        a,b=edge['earlier'],edge['later']
        if a in scenes and b in scenes and edge.get('relation') in ('after','continues'):
            parent[find(b)]=find(a);edges.append(deepcopy(edge))
    groups={}
    for sid in scenes:groups.setdefault(find(sid),[]).append(sid)
    return [dict(id='process:'+digest(sorted(ids)),scene_ids=ids,
        edges=[e for e in edges if e['earlier'] in ids],
        members={sid:list(scenes[sid]['metadata'].get('member_ids',[])) for sid in ids},
        authority='inherited_or_confirmed_edges_only') for ids in groups.values()]

def partition(loop,tasks):
    stages={name:{} for name in STAGES}
    sizes={sid:len(c['scene_ids']) for c in process_components(loop) for sid in c['scene_ids']}
    def priority(item):
        tid,t=item
        # Size only schedules work; it never establishes a main story or order.
        size=max(sizes.get(t.get('target'),1),sizes.get(t.get('previous_navigation'),1))
        return (-size,tid)
    for tid,t in sorted(tasks.items(),key=priority):
        layer=loop.scopes.get(t.get('target'),{}).get('layer')
        stage='process_seams' if t.get('kind')=='time_connection' or (layer in ('world','environment','scene') and t.get('kind')!='identity') else 'local_links' if layer=='event' else 'attachments'
        stages[stage][tid]=t
    return stages

def stage_packet(loop,stage,tasks,initial):
    packet=deepcopy(initial)
    targets={v.get('target') for v in tasks.values()}|{v.get('previous_navigation') for v in tasks.values()}
    # Caller may have assembled all tiers. Rebuild evidence for current work only.
    packet.pop('endpoint_evidence',None);packet.pop('comparison_candidates',None)
    packet.pop('people',None)  # Full entity catalog stays behind typed tools.
    if 'process_candidates' in packet:packet['process_candidates']=[r for r in packet['process_candidates'] if r.get('id') in targets]
    if 'local_feedback' in packet:packet['local_feedback']=[r for r in packet['local_feedback'] if r.get('task') in tasks]
    if 'prior_proposals' in packet:packet['prior_proposals']={k:v for k,v in packet['prior_proposals'].items() if k in tasks}
    components=process_components(loop)
    def touches(sid,members):
        if sid in targets:return True
        try:
            version=json.loads(sid)[0]
            return any(json.dumps([version,'event',m],ensure_ascii=False) in targets for m in members)
        except (ValueError,TypeError):return bool(targets.intersection(members))
    relevant=[c for c in components if any(touches(s,m) for s,m in c['members'].items())]
    # Entire connected path remains navigable; only current member lists travel.
    packet['process_components']=[dict(id=c['id'],scene_count=len(c['scene_ids']),
        seam_scenes=[s for s,m in c['members'].items() if touches(s,m)],
        authority=c['authority'],expand_tool='navigate') for c in relevant]
    if 'background_candidates' in packet:
        from .material_navigation import routes
        allowed=set(getattr(loop,'seen',set()))
        for target in targets:
            if target in loop.scopes:allowed.update(r['id'] for r in routes(loop,target,'world'))
        packet['background_candidates']=[c for c in packet['background_candidates'] if c['id'] in allowed]
    packet['work_stage']=stage
    return packet
