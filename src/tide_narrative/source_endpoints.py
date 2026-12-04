"""Model-selected source mentions; local registration does not infer identity."""
import json
from copy import deepcopy
from .pipeline import digest

def register(loop,call):
    task=loop.run_tasks[call['task_id']]
    proofs=[loop.proofs[p] for p in call['evidence_ids']]
    if not proofs:raise ValueError('source endpoint requires read evidence')
    versions={p['version'] for p in proofs}
    if len(versions)!=1:raise ValueError('one local mention version required')
    version=next(iter(versions));allowed=task.get('candidate_versions',task.get('prior_versions',[]))+[json.loads(task['target'])[0]]
    if version not in allowed:raise ValueError('source endpoint outside task')
    surface=call['surface']
    if not surface or not any(surface in p['quote'] for p in proofs):raise ValueError('surface must occur in selected original')
    refs=[{k:p[k] for k in ('source','start','end','quote')} for p in proofs]
    local='source-ref:'+digest([version,surface,refs])[:24]
    sid=json.dumps([version,'reference',local],ensure_ascii=False)
    payload=dict(id=local,names=[surface],source_refs=refs,identity_subject_type='unspecified',authority='model_selected_source_reference_not_identity')
    receipt=dict(task_id=call['task_id'],surface=surface,proofs=proofs,endpoint=sid)
    with loop.index.db:
        loop.index.db.execute('CREATE TABLE IF NOT EXISTS source_endpoint_receipts(id TEXT PRIMARY KEY,version TEXT,payload TEXT)')
        loop.index.db.execute('INSERT OR IGNORE INTO source_endpoint_receipts VALUES(?,?,?)',(local,version,json.dumps(receipt,ensure_ascii=False)))
        loop.index.db.execute('INSERT OR IGNORE INTO reference VALUES(?,?,?,?)',(version,local,surface,json.dumps(payload,ensure_ascii=False)))
        for ref in refs:loop.index.db.execute('INSERT OR IGNORE INTO source_index VALUES(?,?,?,?)',(version,'reference',local,ref['source']))
    loop.identity_endpoints[sid]=dict(layer='reference',body=surface,payload=deepcopy(payload))
    loop.scopes[sid]=dict(id=sid,layer='reference',content=surface,metadata=payload,source_refs=[dict(version=version,**r) for r in refs])
    return dict(reused=False,result=dict(endpoint=sid,material=loop.read([sid]),establishes_identity=False,establishes_knowledge=False))
