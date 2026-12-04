"""Stable keys for established actor slots, never string-similarity identity merges."""
from .pipeline import digest

def registry(claims):
    entities={};legacy={}
    for key,c in claims.items():
        v=c['value']
        if c['kind']=='entity':entities[key]={'id':key,'labels':[v['label']]}
    for c in claims.values():
        v=c['value'];names=([v['actor']] if 'actor' in v else [])+v.get('participants',[])
        for name in names:
            if not isinstance(name,str):continue
            if name in entities or name.startswith('person:'):continue
            eid='person:'+digest(name)[:16]
            legacy[name]=eid;entities.setdefault(eid,{'id':eid,'labels':[name]})
    for c in claims.values():
        if c['kind']=='alias':
            v=c['value'];eid=v['entity']
            if eid in entities and v['label'] not in entities[eid]['labels']:entities[eid]['labels'].append(v['label'])
    return entities,legacy

def actor_id(name,claims):
    _,legacy=registry(claims)
    return legacy.get(name,name)
