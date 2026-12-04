"""Publish accepted chapter identity equations without replacing immutable IDs."""
import json
from copy import deepcopy
from .pipeline import digest


def accept(index, version, result):
    old=json.loads(index.db.execute('SELECT payload FROM snapshots WHERE version=?',(version,)).fetchone()[0])
    if old.get('raw_output')!=result.get('raw_output') or old['archive']['units']!=result['archive']['units']:
        raise ValueError('chapter binding source/output changed')
    refs={r['id']:r for r in old['archive'].get('contextual_references',[])}
    people={r['id'] for r in old['archive'].get('entities',[])}
    units={u['id']:u['text'] for u in old['archive']['units']}
    bindings={b['id']:b for b in result['archive'].get('context_bindings',[])}
    key=lambda layer,r:json.dumps([version,layer,r],ensure_ascii=False)
    endpoint=lambda r:key('person' if r in people else 'reference',r)
    prepared=[]
    for row in result.get('stage_three_binding_receipts',[]):
        d=row['decision']
        if d['status']!='connected':continue
        b=bindings[row['binding']];ref=refs.get(row['task'])
        if not ref or b.get('status') not in ('accepted','confirmed') or b['scope']!=ref['scope'] or ref['surface'] not in b['aliases']:
            raise ValueError('binding scope mismatch')
        if d.get('connection_kind')!=b.get('relation_kind') or d['members']!=b['members']:
            raise ValueError('binding receipt mismatch')
        if any(m not in refs and m not in people for m in d['members']):raise ValueError('binding endpoint missing')
        if not b.get('evidence') or not d.get('evidence'):raise ValueError('binding evidence missing')
        for evidence in b['evidence']+d['evidence']:
            text=units[evidence['source']]
            if text[evidence['start']:evidence['end']]!=evidence['quote']:raise ValueError('binding evidence changed')
        rid='accepted-reference:'+digest([version,row])
        receipt=None
        if d['connection_kind']=='same_entity':
            if len(d['members'])!=1:raise ValueError('identity requires one member')
            decision=dict(status='connected',from_id=endpoint(d['members'][0]),to_id=endpoint(row['task']),
                relation='same_entity',reason=d['reason'],evidence=[dict(e,version=version) for e in d['evidence']],
                evidence_ids=d.get('evidence_ids',[]),reused_edges=[])
            receipt=dict(id=rid,task=dict(kind='accepted_chapter_identity',target=decision['to_id'],binding=b['id']),
                decision=decision,authority='confirmed_chapter_binding_not_character_knowledge',original_receipt=deepcopy(row))
        prepared.append((rid,dict(binding=b,original_receipt=row,connection=receipt)))
    # Validate every item before opening the write transaction.
    with index.db:
        index.db.execute('CREATE TABLE IF NOT EXISTS accepted_reference_bindings (id TEXT PRIMARY KEY, version TEXT, payload TEXT)')
        index.db.execute('CREATE TABLE IF NOT EXISTS scene_decisions (id TEXT PRIMARY KEY, task TEXT, payload TEXT)')
        for rid,payload in prepared:
            encoded=json.dumps(payload,ensure_ascii=False,sort_keys=True)
            index.db.execute('INSERT OR IGNORE INTO accepted_reference_bindings VALUES (?,?,?)',(rid,version,encoded))
            if payload['connection']:
                index.db.execute('INSERT OR IGNORE INTO scene_decisions VALUES (?,?,?)',
                    (rid,rid,json.dumps(payload['connection'],ensure_ascii=False,sort_keys=True)))
    return dict(accepted=len(prepared),connections=sum(p['connection'] is not None for _,p in prepared),
                receipt_ids=[r for r,_ in prepared],source_unchanged=True)


def records(index,versions):
    if not index.db.execute("SELECT 1 FROM sqlite_master WHERE name='accepted_reference_bindings'").fetchone():return []
    from .receipt_validity import invalid
    blocked=invalid(index)
    return [json.loads(raw) for rid,v,raw in index.db.execute('SELECT id,version,payload FROM accepted_reference_bindings ORDER BY id') if v in versions and rid not in blocked]


def reference_snapshot(index,version):
    value=json.loads(index.db.execute('SELECT payload FROM snapshots WHERE version=?',(version,)).fetchone()[0])
    bindings=value['archive'].setdefault('context_bindings',[]);known={b['id'] for b in bindings}
    for r in records(index,[version]):
        if r['binding']['id'] not in known:
            bindings.append(deepcopy(r['binding']));known.add(r['binding']['id'])
    return value
