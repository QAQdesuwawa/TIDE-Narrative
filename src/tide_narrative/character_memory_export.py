"""Deterministic candidate memories, scoped content only; no measurement call."""
import json
from copy import deepcopy
from collections import defaultdict
from .scene_linking import key

def export_memories(index,versions,identity_receipts=(),identity_bundle=None):
    from .accepted_reference_index import records,reference_snapshot
    from .receipt_validity import stored
    persisted={r['id']:r for r in stored(index)}
    versions=list(dict.fromkeys(versions))
    selected=set(versions)
    # Export is a database consumer, not dependent on the caller retaining
    # the preceding loop's return value. Only this export's endpoints apply.
    def in_scope(receipt):
        d=receipt.get('decision',{})
        if d.get('status')!='connected' or d.get('multi_connection'):return False
        endpoints=[d.get('from_id'),d.get('to_id')]+d.get('member_ids',[])
        try:return all(json.loads(p)[0] in selected for p in endpoints)
        except (TypeError,ValueError,IndexError):return False
    combined={rid:r for rid,r in persisted.items() if in_scope(r)}
    for r in identity_receipts:
        if r['decision'].get('multi_connection'):
            for rid in r['decision'].get('receipt_ids',[]):
                if rid in persisted and in_scope(persisted[rid]):combined[rid]=persisted[rid]
        else:
            receipt=persisted.get(r['id'],r)
            if in_scope(receipt):combined[r['id']]=receipt
    for row in records(index,versions):
        if row['connection']:combined[row['connection']['id']]=row['connection']
    from .receipt_validity import active
    identity_receipts=active(index,combined.values())
    from .identity_catalog import catalog
    people,identity_aliases=catalog(index,versions)
    parent={p:p for p in people}
    def find(p):
        while parent[p]!=p:p=parent[p]
        return p
    accepted=[]
    for receipt in identity_receipts:
        d=receipt['decision']
        if d['status']!='connected' or d['relation']!='same_entity':continue
        a,b=d['from_id'],d['to_id']
        if a not in people or b not in people or not d.get('evidence'):raise ValueError('identity binding lacks sourced endpoints')
        parent[find(b)]=find(a);accepted.append(receipt['id'])
    groups={};unresolved=[];held=[];positions={};node_positions={}
    for version in versions:
        from .source_repair import effective_snapshot
        snapshot=effective_snapshot(index,version)
        for pos,node in enumerate(snapshot['nodes']):node_positions[key(version,'event',node['id'])]=pos
        for pos,phase in enumerate(p for scene in snapshot['archive'].get('scenes',[]) for p in scene.get('phases',[])):
            positions[key(version,'scene','scene:'+phase['id'])]=(versions.index(version),pos)
        scenes=index.browse(version,'scene')
        memberships=defaultdict(list)
        for scene in scenes:
            for event in scene['payload']['member_ids']:memberships[event].append(scene['id'])
        for row in index.browse(version,'event'):
            if row['payload'].get('status')=='held':held.append(dict(version=version,event=row['id'],pending=row['payload'].get('pending_fields',[])))
        for row in index.browse(version,'acquisition'):
            d=row['payload'];person=identity_aliases.get((version,d['entity']),key(version,'person',d['entity']))
            if person not in people:
                unresolved.append(dict(version=version,delivery=deepcopy(d),reason='recipient_not_bound_to_person'));continue
            root=find(person)
            g=groups.setdefault(root,dict(id=root,identities=[],episodes={},authority='candidate_for_measurement_not_committed_memory'))
            if person not in g['identities']:g['identities'].append(person)
            # Source group membership can be multiple: index once, references keep all.
            refs=memberships.get(d['content_ref'],[])
            group=refs[0] if len(refs)==1 else 'unplaced:'+d['content_ref']
            episode_key=key(version,'scene',group)
            episode=g['episodes'].setdefault(episode_key,dict(id=episode_key,version=version,scene_refs=refs,memories=[]))
            episode['memories'].append(dict(id=key(version,'acquisition',d['id']),event=key(version,'event',d['content_ref']),
                observer=person,content=d['content'],modes=deepcopy(d.get('modes',[])),time_context=deepcopy(d.get('time_context',[])),
                interaction=d.get('interaction'),authority=d.get('authority')))
    for g in groups.values():
        for episode in g['episodes'].values():
            episode['memories'].sort(key=lambda m:(node_positions.get(m['event'],float('inf')),m['id']))
            episode['order']='source_interaction_navigation; explicit time_context takes precedence'
        g['episodes']=sorted(g['episodes'].values(),key=lambda e:positions.get(e['id'],(versions.index(e['version']),float('inf'))))
    result = dict(schema='character-memory-candidates-v1',characters=list(groups.values()),identity_connections=accepted,
        process_connections=[dict(id=r['id'],from_id=r['decision']['from_id'],to_id=r['decision']['to_id'],relation=r['decision']['relation'],authority=r['authority'],**({'member_ids':deepcopy(r['decision']['member_ids'])} if r['decision'].get('relation')=='group_members' else {})) for r in identity_receipts if r['decision']['status']=='connected' and r['decision']['relation']!='same_entity'],
        unresolved_recipients=unresolved,held_materials=held,world_not_delivered=True,
        order='chapter/source navigation; not a globally confirmed event timeline',measurement_executed=False)

    from .memory_identity_adapter import present, from_index
    if identity_bundle is None:identity_bundle=from_index(index,versions)
    presented=present(result,identity_bundle)
    from .local_reference_materials import build as reference_materials
    presented['local_reference_materials']=[dict(version=v,**reference_materials(reference_snapshot(index,v))) for v in versions]
    from .scene_linking import SceneLinking
    from .confirmed_memory_order import order_view
    order_loop=SceneLinking(index,versions)
    presented['confirmed_order']=order_view(presented['characters'],order_loop.scopes,order_loop.confirmed)
    presented['material_placement']=order_loop.placement_index()
    for character in presented['characters']:
        view=presented['confirmed_order'][character['id']]
        view['placement_refs']={m['id']:m['event'] for ep in character['episodes'] for m in ep['memories']}
    presented['order']='episodes=source navigation; confirmed_order=partial process order with typed constraints'
    return presented
