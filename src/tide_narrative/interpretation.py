"""Append-only interpretation ledger with versioned, reversible projections."""
from copy import deepcopy
from .pipeline import digest

KINDS={'identity','time','knowledge','thread','question','resolution','connection','interaction','scene','experience','restatement','entity','alias','aspect'}
def empty():return {'schema':'interpretation-v1','transactions':[]}

def project(ledger,at=None):
    materials={};claims={};revoked=set();txs=ledger['transactions'][:at]
    for tx in txs:
        materials.update(deepcopy(tx['materials']))
        claims.update(deepcopy(tx['claims']))
        revoked.update(tx['revoke'])
    status={};active_supports={}
    for key,c in claims.items():
        valid=[]
        for i,b in enumerate(c['supports']):
            if all(status.get(d)=='active' for d in b['depends']):valid.append(i)
        status[key]='revoked' if key in revoked else ('active' if valid else 'needs_review')
        active_supports[key]=valid
    # Structural bindings can target the same transaction; propagate their invalidation.
    changed=True
    while changed:
        changed=False
        for key,c in claims.items():
            structural=[c['value'][f] for f in ('interaction','extends','scene') if c['value'].get(f)]
            valid=[i for i,b in enumerate(c['supports']) if all(status.get(d)=='active' for d in b['depends'])]
            if status[key]=='active' and (not valid or any(status.get(r)!='active' for r in structural)):
                status[key]='needs_review';changed=True
            active_supports[key]=valid
    active={k:c for k,c in claims.items() if status[k]=='active'}
    # Thread checkpoints are explicit reviewed interpretations, not graph sinks.
    threads={}
    from .entities import actor_id
    for k,c in active.items():
        if c['kind']=='thread':threads[actor_id(c['value']['actor'],active)]={'claim':k,**c['value']}
    resolved={c['value']['question'] for c in active.values() if c['kind']=='resolution'}
    pending={k:c for k,c in active.items() if c['kind']=='question' and k not in resolved}
    from .continuity import assemble
    continuity=assemble(active)
    return dict(continuity=continuity,revision=len(txs),materials=materials,claims=claims,status=status,active=active,
                supports=active_supports,threads=threads,pending=pending)

def commit(ledger,*,transaction,base,materials,claims,revoke=(),receipt,binding):
    """Accept frozen evidence under explicit review policy; no semantic inference."""
    body=dict(transaction=transaction,base=base,materials=materials,claims=claims,revoke=list(revoke),receipt=receipt,binding=binding)
    fp=digest(body)
    for tx in ledger['transactions']:
        if tx['transaction']==transaction:
            if tx['fingerprint']!=fp:raise ValueError('transaction identity reused with different content')
            return deepcopy(ledger)
    view=project(ledger)
    if base!=view['revision']:raise ValueError('stale interpretation version')
    if not receipt.get('reviewer') or not receipt.get('request_hash') or not receipt.get('response_hash') or not binding:raise ValueError('frozen receipt required')
    if set(materials)&set(view['materials']) or set(claims)&set(view['claims']):raise ValueError('immutable identity overwrite')
    allmat={**view['materials'],**materials}
    for r in revoke:
        if r not in view['active']:raise ValueError('revoke inactive or unknown interpretation')
    for key,c in claims.items():
        if c['kind'] not in KINDS or not isinstance(c['value'],dict) or not c['supports']:raise ValueError('claim contract')
        for branch in c['supports']:
            if set(branch)!={'evidence','depends'} or not branch['evidence']:raise ValueError('proof branch')
            for dep in branch['depends']:
                if dep not in view['active'] or dep in revoke:raise ValueError('dependency must be active prior interpretation')
            for e in branch['evidence']:
                m=allmat.get(e['material'])
                if m is None or e['version']!=digest(m):raise ValueError('stale source')
                texts=[m['content']]+[x['原文'] for x in m['evidence']]
                if not e['quote'] or not any(e['quote'] in t for t in texts):raise ValueError('unlocated evidence')
        v=c['value']
        if c['kind']=='aspect':
            from .narrative_aspects import validate_value
            validate_value(v,allmat)
        if c['kind']=='thread' and (not v.get('actor') or v.get('material') not in allmat):raise ValueError('thread anchor')
        if c['kind']=='resolution':
            q=v.get('question')
            if q not in view['pending'] or not v.get('answer'):raise ValueError('resolution target')
            if any(q not in b['depends'] for b in c['supports']):raise ValueError('resolution depends on question')
        if c['kind']=='time':
            if v.get('relation') not in {'before','overlap','unknown'} or v.get('subject') not in allmat or (v.get('anchor') is not None and v['anchor'] not in allmat):raise ValueError('time target')
            if v['relation']!='unknown' and v.get('anchor') is None:raise ValueError('time anchor required')
        if c['kind'] in {'knowledge','experience'}:
            if not v.get('actor') or v.get('at') not in allmat or not v.get('delivered'):raise ValueError('knowledge acquisition')
            for e in v['delivered']:
                source=allmat.get(e['material'])
                if source is None or e.get('version')!=digest(source) or not e['quote'] or not any(e['quote'] in text for text in [source['content']]+[x['原文'] for x in source['evidence']]):raise ValueError('knowledge delivery source')
    from .continuity import validate
    validate(view,claims,allmat,set(revoke))
    result=deepcopy(ledger);result['transactions'].append({**deepcopy(body),'fingerprint':fp,'step':base+1})
    final=project(result);graph={}
    for c in final['active'].values():
        v=c['value']
        if c['kind']=='time' and v['relation']=='before':graph.setdefault(v['subject'],[]).append(v['anchor'])
    for v in final['continuity']['interactions'].values():
        phases={p['id']:p['materials'] for p in v['phases']}
        for a,b in v['before']:
            for left in phases[a]:graph.setdefault(left,[]).extend(phases[b])
    done=set();visiting=set()
    def visit(n):
        if n in visiting:raise ValueError('temporal cycle')
        if n in done:return
        visiting.add(n)
        for x in graph.get(n,[]):visit(x)
        visiting.remove(n);done.add(n)
    for n in graph:visit(n)
    return result

def evidence(materials,key,quote):return dict(material=key,version=digest(materials[key]),quote=quote)

def actor_view(ledger,actor,known_through):
    """Consumer supplies an established story-time cut, never a chapter number."""
    v=project(ledger);cards=[]
    from .entities import actor_id
    selected=actor_id(actor,v['claims'])
    for key,c in v['active'].items():
        x=c['value']
        if c['kind'] in {'knowledge','experience'} and x.get('status','known')=='known' and actor_id(x['actor'],v['claims'])==selected and x['at'] in known_through:
            cards.append(dict(claim=key,kind=c['kind'],event=v['continuity']['events'].get(x['at'],x['at']),at=x['at'],acquisition=x.get('acquisition','未说明'),delivered=deepcopy(x['delivered'])))
    from .narrative_aspects import PERSONAL,personal_card
    for key,c in v['active'].items():
        x=c['value']
        if c['kind']=='aspect' and x.get('scope')!='system' and x['category'] in PERSONAL and actor_id(x['actor'],v['claims'])==selected and x['at'] in known_through:
            cards.append(personal_card(key,c,v['continuity']['events'].get(x['at'],x['at'])))
    from .shared_experience import experiences
    return dict(actor=actor,revision=v['revision'],cards=cards,
                interactions=experiences(ledger,actor,known_through)['interactions'])
