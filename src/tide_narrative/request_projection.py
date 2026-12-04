"""Single presentation of established state. Full receipts stay in the ledger."""
from copy import deepcopy
from .entities import registry

def compact_packet(packet,view):
    result=deepcopy(packet);ctx=result['context']
    entities,legacy=registry(view['active'])
    current='\n'.join(u['text'] for u in packet['units'])
    def actors(value):
        v=deepcopy(value)
        if 'actor' in v:v['actor']=legacy.get(v['actor'],v['actor'])
        if 'participants' in v:v['participants']=[legacy.get(x,x) for x in v['participants']]
        if 'delivered' in v:
            v['delivered']=[dict(source=e['material'],span=e.get('span'),**({} if e.get('span') is not None else {'quote':e['quote']})) for e in v['delivered']]
        return v
    rows=[]
    for key,c in view['active'].items():
        if c['kind'] in {'thread','interaction','scene'}:continue
        rows.append(dict(id=key,kind=c['kind'],value=actors(c['value']),support_ids=list(dict.fromkeys(e['material'] for b in c['supports'] for e in b['evidence']))))
    for kind,table in [('interaction','interactions'),('scene','scenes')]:
        for root,v in view['continuity'][table].items():
            v=actors(v);latest=v.pop('latest');v.pop('extends',None)
            rows.append(dict(id=latest,root=root,kind=kind,value=v))
    ctx['interpretations']=rows
    ctx['threads']=[actors(t) for t in ctx['threads']]
    ctx['events']=ctx.pop('continuity')['events']
    ctx['entities']=[dict(id=k,display_names=[label for label in e['labels'] if label in current]) for k,e in sorted(entities.items())]
    ctx['entity_contract']='stable-actor-v1'
    # Associate source material subjects with established IDs, without rewriting text.
    for source in ctx['sources']:
        subjects=view['materials'][source['id']].get('subjects',[])
        ids=list(dict.fromkeys(legacy[x] for x in subjects if x in legacy))
        if ids:source['subjects']=ids
    return result
