"""Persist already accepted presentation bindings, without judging new names."""
import json
from copy import deepcopy
from .pipeline import digest


def accept(index, bundle, delivery_ids, source_receipt):
    from .memory_identity_adapter import restore
    from .identity_presentation import render_task
    from .identity_catalog import catalog
    if not source_receipt:raise ValueError('presentation requires source receipt')
    registry=restore(bundle)
    prepared=[]
    for tid in delivery_ids:
        version,layer,did=json.loads(tid)
        if layer!='acquisition':raise ValueError('presentation target must be acquisition')
        d=index.get(version,layer,did)
        _,aliases=catalog(index,[version])
        observer=aliases.get((version,d['entity']),json.dumps([version,'person',d['entity']],ensure_ascii=False))
        at=json.dumps([version,'event',d['content_ref']],ensure_ascii=False)
        decision=bundle['bindings'][tid]
        if (decision.get('status')!='bound' or decision.get('content_hash')!=digest(d['content'])
                or decision.get('observer')!=observer or decision.get('at')!=at):
            raise ValueError('presentation binding does not match current delivery')
        views={m['view'] for m in decision['mentions']};names={m['name'] for m in decision['mentions']}
        selected_views=[r for r in bundle['views'] if r['id'] in views]
        selected_names=[r for r in bundle['names'] if r['id'] in names]
        # This adapter imports existing same-time reference judgments only.
        # It never infers a temporal knowledge transition from a later name.
        if not views or any(v['anchor']!=at or v['observer']!=observer for v in selected_views):
            raise ValueError('presentation view scope mismatch')
        if any(n['at']!=at or n.get('mode')!='reference' for n in selected_names):
            raise ValueError('only same-time reference bindings can be imported')
        snap=json.loads(index.db.execute('SELECT payload FROM snapshots WHERE version=?',(version,)).fetchone()[0])
        units={u['id']:u['text'] for u in snap['archive']['units']}
        scope=bundle['scopes'][at]
        if not scope.get('source_refs') or any(not r.get('quote') or r['quote'] not in units.get(r.get('source'),'') for r in scope['source_refs']):
            raise ValueError('presentation source is not bound to chapter text')
        render_task(dict(content=d['content'],observer=observer,at=at),decision['mentions'],registry)
        payload=dict(bindings={tid:deepcopy(decision)},scopes={at:deepcopy(scope)},
            views=deepcopy(selected_views),names=deepcopy(selected_names),source_receipt=deepcopy(source_receipt))
        prepared.append((tid,version,json.dumps(payload,ensure_ascii=False,sort_keys=True)))
    with index.db:
        index.db.execute('CREATE TABLE IF NOT EXISTS presentation_receipts (delivery TEXT PRIMARY KEY,version TEXT,payload TEXT)')
        for tid,version,raw in prepared:
            old=index.db.execute('SELECT payload FROM presentation_receipts WHERE delivery=?',(tid,)).fetchone()
            if old and old[0]!=raw:raise ValueError('existing presentation receipt conflict')
            index.db.execute('INSERT OR IGNORE INTO presentation_receipts VALUES (?,?,?)',(tid,version,raw))
    return len(prepared)


def mount(index, versions, bundle):
    if not index.db.execute("SELECT 1 FROM sqlite_master WHERE name='presentation_receipts'").fetchone():return bundle
    for tid,version,raw in index.db.execute('SELECT delivery,version,payload FROM presentation_receipts ORDER BY delivery'):
        if version not in versions:continue
        row=json.loads(raw);decision=row['bindings'][tid]
        current=bundle['projections'].get(tid)
        if not current or any(current[k]!=decision[k] for k in ('content_hash','observer','at')):
            bundle['binding_diagnostics'].append(dict(delivery=tid,reason='stored_presentation_stale',authority='metadata_alignment_not_semantic_failure'))
            continue
        bundle['bindings'][tid]=decision
        for at,scope in row['scopes'].items():
            target=bundle['scopes'].setdefault(at,dict(source_refs=[]))
            for ref in scope['source_refs']:
                if ref not in target['source_refs']:target['source_refs'].append(ref)
        for field in ('views','names'):
            known={r['id']:r for r in bundle[field]}
            for value in row[field]:
                if value['id'] in known and known[value['id']]!=value:raise ValueError('presentation registry conflict')
                if value['id'] not in known:bundle[field].append(value);known[value['id']]=value
        for diagnostic in bundle['binding_diagnostics']:
            if diagnostic.get('delivery')==tid and diagnostic.get('reason') in ('label_absent_from_projection','label_repeated_in_projection'):
                diagnostic['resolution']='reused_persisted_presentation'
                diagnostic['resolution_source']=deepcopy(row['source_receipt'])
    return bundle
