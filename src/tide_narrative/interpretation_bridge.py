"""Bridges to existing reviewed identity/knowledge and all-history query tools."""
from copy import deepcopy
from .pipeline import digest
from .interpretation import evidence,project
from .coreference_registry import mention,retrieve
from .perspective import validate_fragment

def identity_claim(records,decision):
    if not decision.get('reviewer') or decision['relation'] not in {'same','different','unknown'}:raise ValueError('identity review')
    for m in (decision['left'],decision['right']):
        if mention(records,m['material'],m['quote'],m['kind'],m['location'])!=m:raise ValueError('identity source')
    if any(digest(records[k])!=v for k,v in decision['evidence'].items()):raise ValueError('identity evidence version')
    es=[evidence(records,k,records[k]['content']) for k in decision['evidence']]
    return dict(kind='identity',value={k:deepcopy(decision[k]) for k in ('left','right','relation')},supports=[dict(evidence=es,depends=[])],legacy_receipt=decision['id'])

def knowledge_claim(records,row,acquisition_material):
    if row.get('review')!='accepted' or acquisition_material not in records:raise ValueError('knowledge accepted/time mapping required')
    for f in row['proof']+row['delivered']:validate_fragment(f,records)
    return dict(kind='knowledge',value=dict(actor=row['actor'],at=acquisition_material,
        acquisition=row['acquisition'],delivered=[evidence(records,f['material'],f['text']) for f in row['delivered']],
        legacy_clock=row['clock'],legacy_at=row['at'],status=row['status'],object=row['object'],perspective_ref=row.get('perspective_ref')),
        supports=[dict(evidence=[evidence(records,f['material'],f['text']) for f in row['proof']],depends=[])],legacy_receipt=row['id'])

def query_history(ledger,task,operation,semantic_search=None):
    """No chapter-distance gate; candidates are not accepted interpretations."""
    v=project(ledger)
    if not task.get('question') or any(k not in v['materials'] for k in task.get('focus',[])):raise ValueError('query task')
    records=v['materials']
    if operation['type']=='semantic':
        if semantic_search is None:raise ValueError('semantic backend unavailable; no silent lexical substitution')
        ids=semantic_search(operation['query'],deepcopy(records))
        if any(k not in records for k in ids):raise ValueError('semantic source identity')
        found={k:records[k] for k in ids}
    else:found=retrieve(records,operation)['materials']
    state_version=digest(ledger)
    return dict(task=deepcopy(task),operation=deepcopy(operation),interpretation_version=state_version,
        cache_key=digest([task,operation,state_version]),candidates=deepcopy(found),status='candidates_only')

def focus_context(ledger,query):
    v=project(ledger)
    if query['interpretation_version']!=digest(ledger):raise ValueError('stale query requires recheck')
    selected=set(query['candidates'])|set(query['task'].get('focus',[]));claims=set()
    for key,c in v['active'].items():
        if any(e['material'] in selected for b in c['supports'] for e in b['evidence']):claims.add(key)
    todo=list(claims)
    while todo:
        key=todo.pop();c=v['active'][key]
        for i,b in enumerate(c['supports']):
            if i not in v['supports'][key]:continue
            selected.update(e['material'] for e in b['evidence'])
            for dep in b['depends']:
                if dep not in claims:claims.add(dep);todo.append(dep)
    return dict(task=query['task'],revision=v['revision'],claims={k:v['active'][k] for k in sorted(claims)},materials={k:v['materials'][k] for k in sorted(selected)})
