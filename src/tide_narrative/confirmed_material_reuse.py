"""Reuse confirmed evidence across extraction runs without rewriting deliveries."""
from copy import deepcopy
import json
from .nearby_references import active_context_bindings
from .semantic_materials_r74 import accept


def reuse_bindings(current, prior):
    """Same source, same local reference, existing targets, confirmed judgment only."""
    archive = deepcopy(current['archive'])
    old = prior['archive']
    units = {u['id']: u['text'] for u in archive['units']}
    if units != {u['id']: u['text'] for u in old['units']}:
        return current, dict(reused=[], skipped='source_changed')
    if archive.get('scenes') != old.get('scenes'):
        return current, dict(reused=[], skipped='phase_context_changed')
    refs = {r['id']: r for r in archive.get('contextual_references', [])}
    old_refs = {r['id']: r for r in old.get('contextual_references', [])}
    people = {e['id']: e for e in archive.get('entities', [])}
    old_people = {e['id']: e for e in old.get('entities', [])}
    def same(uid):
        if uid in refs and uid in old_refs:
            return all(refs[uid].get(k) == old_refs[uid].get(k) for k in ('surface','scope'))
        return uid in people and people[uid] == old_people.get(uid)
    reused, skipped = [], []
    known = {b['id'] for b in archive.get('context_bindings', [])}
    for binding in active_context_bindings(old):
        if binding['id'] in known:
            continue
        targets = [r['id'] for r in refs.values()
                   if r['scope'] == binding['scope'] and r['surface'] in binding['aliases']]
        valid = targets and all(same(uid) for uid in targets + binding['members'])
        valid = valid and all(units.get(e['source'], '')[e['start']:e['end']] == e['quote']
                              for e in binding['evidence'])
        if not valid:
            skipped.append(binding['id']); continue
        archive.setdefault('context_bindings', []).append(deepcopy(binding))
        reused.append(binding['id'])
    if not reused:
        return current, dict(reused=[], skipped=skipped)
    result = accept(archive, current['raw_output'])
    if len(result['nodes']) != len(current['nodes']):
        raise ValueError('confirmed reuse changed material count')
    node_ids = {}
    for before_node, after_node in zip(current['nodes'], result['nodes']):
        if any(before_node.get(k) != after_node.get(k) for k in ('line','content','evidence')):
            raise ValueError('confirmed reuse changed material source or body')
        node_ids[before_node['id']] = after_node['id']
    # Identity changes may fan out a confirmed group, but never add/change text.
    fields = ('content','content_ref','modes','quotes','temporal_notes','time_context')
    signature = lambda d: json.dumps({k:d.get(k) for k in fields},ensure_ascii=False,sort_keys=True)
    before = {signature(dict(d, content_ref=node_ids[d['content_ref']])) for d in current['deliveries']}
    after = {signature(d) for d in result['deliveries']}
    if before != after:
        raise ValueError('confirmed reuse changed acquired semantic material')
    receipt = dict(reused=reused, skipped=skipped, source_unchanged=True,
                   raw_output_unchanged=True, acquired_content_unchanged=True,
                   local_material_id_remap={a:b for a,b in node_ids.items() if a!=b},
                   authority='existing_confirmed_context_equations')
    result['confirmed_reuse_receipt'] = receipt
    return result, receipt


def reuse_connections(old_index, new_index, version_map):
    """Copy only surviving typed endpoints with covered evidence and dependencies."""
    from .scene_linking import SceneLinking
    from .receipt_validity import active, stored
    from .pipeline import digest
    old_loop=SceneLinking(old_index,list(version_map))
    new_loop=SceneLinking(new_index,list(version_map.values()))
    endpoint_map={}
    for sid in old_loop.identity_endpoints:
        aliases=[(v,r) for (v,r),endpoint in old_loop.identity_aliases.items() if endpoint==sid]
        choices={new_loop.identity_aliases[(version_map[v],r)] for v,r in aliases
                 if v in version_map and (version_map[v],r) in new_loop.identity_aliases}
        if len(choices)==1:endpoint_map[sid]=next(iter(choices))
    snapshots={v:json.loads(new_index.db.execute('SELECT payload FROM snapshots WHERE version=?',(v,)).fetchone()[0])
               for v in version_map.values()}
    unchanged_versions=set()
    for old,new in version_map.items():
        prior=json.loads(old_index.db.execute('SELECT payload FROM snapshots WHERE version=?',(old,)).fetchone()[0])['archive']
        current=snapshots[new]['archive']
        if prior['units']==current['units'] and prior.get('scenes')==current.get('scenes'):
            unchanged_versions.add(old)
    def contextual_coverage(sid, proof):
        # A confirmed equation belongs to the same source-scoped reference,
        # even when a new extraction selects a shorter quotation within it.
        version=json.loads(sid)[0];snapshot=snapshots[version];archive=snapshot['archive']
        references={r['id']:r for r in archive.get('contextual_references',[])}
        aliases=[r for (v,r),endpoint in new_loop.identity_aliases.items() if v==version and endpoint==sid]
        allowed=set()
        for rid in aliases:
            ref=references.get(rid)
            if not ref:continue
            scope=ref['scope'];allowed.update(scope.get('units',[]))
            allowed.update(u for s in archive.get('scenes',[]) for p in s['phases']
                           if p['id'] in scope.get('phases',[]) for u in p['units'])
        text=next((u['text'] for u in archive['units'] if u['id']==proof['source']),None)
        return proof['source'] in allowed and text is not None and text[proof['start']:proof['end']]==proof['quote']
    def remap(value):
        if isinstance(value,str):
            if value in endpoint_map:return endpoint_map[value]
            for old,new in version_map.items():
                value=value.replace(json.dumps(old),json.dumps(new))
            return value
        if isinstance(value,list):return [remap(x) for x in value]
        if isinstance(value,dict):return {remap(k):remap(v) for k,v in value.items()}
        return value
    receipts=active(old_index,stored(old_index))
    keys={rid:task for rid,task in old_index.db.execute('SELECT id,task FROM scene_decisions')}
    id_map={r['id']:'connection-reuse:'+digest([r['id'],version_map]) for r in receipts}
    inherited={e['id']:next((n['id'] for n in new_loop.confirmed
        if remap(e['earlier'])==n['earlier'] and remap(e['later'])==n['later']
        and e['relation']==n['relation']),None) for e in old_loop.confirmed if e['id'].startswith('inherited:')}
    candidates={};skipped=[]
    for r in receipts:
        d=r['decision']
        if d.get('status')!='connected':continue
        endpoints=[d['from_id'],d['to_id']]+d.get('member_ids',[])
        if any(json.loads(s)[0] not in unchanged_versions for s in endpoints):
            skipped.append(dict(id=r['id'],reason='source_or_phase_changed'));continue
        if any(remap(s) not in new_loop.scopes for s in endpoints):
            skipped.append(dict(id=r['id'],reason='endpoint_changed'));continue
        valid=True
        for sid in endpoints:
            old,new=old_loop.scopes[sid],new_loop.scopes[remap(sid)]
            if old['layer']!=new['layer']:valid=False;break
            if old['layer'] in ('person','reference'):
                for field in ('names','identity_subject_type'):
                    if old['metadata'].get(field)!=new['metadata'].get(field):valid=False
            elif old['layer']=='event' and old['content']!=new['content']:valid=False
            elif old['layer'] in ('scene','environment','world'):
                ov=json.loads(sid)[0];nv=version_map[ov]
                oa=json.loads(old_index.db.execute('SELECT payload FROM snapshots WHERE version=?',(ov,)).fetchone()[0])['archive']
                na=json.loads(new_index.db.execute('SELECT payload FROM snapshots WHERE version=?',(nv,)).fetchone()[0])['archive']
                if oa['units']!=na['units'] or oa.get('scenes')!=na.get('scenes'):valid=False
        proofs=d.get('evidence',[])
        if not proofs or not set(endpoints)<={p['id'] for p in proofs}:valid=False
        for proof in proofs:
            target=new_loop.scopes.get(remap(proof['id']))
            if target is None:valid=False;break
            covered=any(ref['source']==proof['source'] and ref['start']<=proof['start']
                and ref['end']>=proof['end']
                and ref['quote'][proof['start']-ref['start']:proof['end']-ref['start']]==proof['quote']
                for ref in target['source_refs'])
            if not covered and target['layer']=='reference' and proof['id'] in endpoint_map:
                covered=contextual_coverage(remap(proof['id']),proof)
            if not covered:valid=False;break
        if valid:candidates[r['id']]=r
        else:skipped.append(dict(id=r['id'],reason='scope_or_evidence_changed'))
    changed=True
    while changed:
        changed=False
        for rid,r in list(candidates.items()):
            if any(dep not in candidates and not inherited.get(dep) for dep in r['decision'].get('reused_edges',[])):
                del candidates[rid];changed=True;skipped.append(dict(id=rid,reason='dependency_not_reused'))
    with new_index.db:
        new_index.db.execute('CREATE TABLE IF NOT EXISTS connection_reuse_receipts (id TEXT PRIMARY KEY,payload TEXT)')
        for rid,r in candidates.items():
            row=remap(deepcopy(r));row['id']=id_map[rid]
            row['decision']['reused_edges']=[id_map.get(d) or inherited[d] for d in r['decision'].get('reused_edges',[])]
            row['reuse_provenance']=dict(source_receipt=rid,source_receipt_sha256=digest(r),
                method='typed_endpoints_and_existing_source_coverage',semantic_rejudgment=False,
                endpoint_remap={s:remap(s) for s in (r['decision']['from_id'],r['decision']['to_id'])})
            new_index.db.execute('INSERT OR IGNORE INTO scene_decisions VALUES (?,?,?)',
                (row['id'],remap(keys[rid]),json.dumps(row,ensure_ascii=False)))
            new_index.db.execute('INSERT OR IGNORE INTO connection_reuse_receipts VALUES (?,?)',
                (row['id'],json.dumps(row['reuse_provenance'],ensure_ascii=False)))
    return dict(reused=len(candidates),skipped=skipped,new_semantic_judgments=0)
