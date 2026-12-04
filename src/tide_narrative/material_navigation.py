"""One typed navigation view over immutable indexes and receipt-backed edges."""
import json
from .pipeline import digest

def routes(loop,sid,layer=None):
    if sid not in loop.scopes:raise KeyError(sid)
    result=[];seen=set()
    def add(other,kind,authority,edge_id=None):
        if other not in loop.scopes or other==sid:return
        if layer is not None and loop.scopes[other]['layer']!=layer:return
        token=(other,kind,authority,edge_id)
        if token in seen:return
        seen.add(token);result.append(dict(id=other,kind=kind,authority=authority,edge_id=edge_id))
    version,own_layer,local=json.loads(sid)
    encode=lambda v,l,k:json.dumps([v,l,k],ensure_ascii=False)
    for fl,fi,tl,ti,kind in loop.index.db.execute('SELECT from_layer,from_id,to_layer,to_id,kind FROM links WHERE version=? AND ((from_layer=? AND from_id=?) OR (to_layer=? AND to_id=?))',(version,own_layer,local,own_layer,local)):
        other=encode(version,tl,ti) if (fl,fi)==(own_layer,local) else encode(version,fl,fi)
        # inherited_previous is a navigation record, not another confirmed edge.
        add(other,kind,'stored_navigation')
    units={r['source'] for r in loop.scopes[sid]['source_refs']}
    for unit in sorted(units):
        for target_layer,target_id in loop.index.db.execute('SELECT layer,id FROM source_index WHERE version=? AND unit=?',(version,unit)):
            add(encode(version,target_layer,target_id),'shared_source','retrieval_candidate_only')
    for edge in loop.confirmed:
        if sid in (edge['earlier'],edge['later']):
            add(edge['later'] if sid==edge['earlier'] else edge['earlier'],edge['relation'],'confirmed_relation',edge['id'])
    return result

def packet(loop,targets):
    return dict(nodes={sid:routes(loop,sid) for sid in dict.fromkeys(targets) if sid in loop.scopes},
        semantics='navigation_and_candidates_do_not_establish_character_knowledge',
        tools=dict(navigate={'tool':'navigate','id':'material ID','layer':'optional target layer'},search={'tool':'search','query':'semantic query','layer':'target layer','anchor_id':'optional material ID'}))
