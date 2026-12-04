"""Append-only source repair overlays; semantic正文 stays in the original model receipt."""
import json
from copy import deepcopy
from .pipeline import digest

def effective_snapshot(index,version):
    result=json.loads(index.db.execute('SELECT payload FROM snapshots WHERE version=?',(version,)).fetchone()[0])
    exists=index.db.execute("SELECT 1 FROM sqlite_master WHERE name='source_repair_receipts'").fetchone()
    if exists:
        for (payload,) in index.db.execute('SELECT payload FROM source_repair_receipts WHERE version=? ORDER BY rowid',(version,)):
            row=json.loads(payload);result=row['result']
    return result


def refresh_process_index(index,version):
    """Rebuild only derived scene navigation from the accepted source overlay."""
    result=effective_snapshot(index,version)
    fingerprint=digest([version,result['nodes'],result['archive'].get('scenes',[])])
    index.db.execute('CREATE TABLE IF NOT EXISTS process_refresh_receipts (id TEXT PRIMARY KEY,version TEXT,payload TEXT)')
    if index.db.execute('SELECT 1 FROM process_refresh_receipts WHERE id=?',(fingerprint,)).fetchone():return False
    before=index.browse(version,'scene')
    links=list(index.db.execute("SELECT * FROM links WHERE version=? AND (from_layer='scene' OR to_layer='scene')",(version,)))
    with index.db:
        index.db.execute('INSERT INTO process_refresh_receipts VALUES (?,?,?)',
            (fingerprint,version,json.dumps(dict(previous_scenes=before,previous_links=links,basis='accepted_source_overlay'),ensure_ascii=False)))
        index.db.execute("DELETE FROM links WHERE version=? AND (from_layer='scene' OR to_layer='scene')",(version,))
        index.db.execute("DELETE FROM source_index WHERE version=? AND layer='scene'",(version,))
        index.db.execute('DELETE FROM scene WHERE version=?',(version,))
        index.db.execute('DELETE FROM process_builds WHERE version=?',(version,))
        index._ensure_process_index(version,result)
    return True

def accept(index,version,result,model_receipt):
    old=effective_snapshot(index,version)
    if old==result:return False
    def semantic_lines(raw):
        return [x for x in raw.splitlines() if not x.startswith(('依据：','定位：'))]
    if semantic_lines(old['raw_output'])!=semantic_lines(result['raw_output']):raise ValueError('source repair changed semantic output')
    if old['archive']['units']!=result['archive']['units']:raise ValueError('source changed')
    if len(old['nodes'])!=len(result['nodes']):raise ValueError('node count changed')
    changes=[]
    for a,b in zip(old['nodes'],result['nodes']):
        if a['id']==b['id']:continue
        if a['status']!='held' or b['status']=='held' or a['content']!=b['content']:raise ValueError('only held source repair supported')
        units={u['id']:u['text'] for u in old['archive']['units']}
        if not b['evidence']:raise ValueError('missing source')
        for e in b['evidence']:
            if units[e['source']][e['start']:e['end']]!=e['quote']:raise ValueError('invalid source')
        changes.append((a,b))
    prior={d['id']:d for d in old['deliveries']};fresh={d['id']:d for d in result['deliveries']}
    if any(fresh.get(k)!=v for k,v in prior.items()):raise ValueError('existing delivery changed')
    targets={b['id'] for a,b in changes}
    additions=[d for k,d in fresh.items() if k not in prior]
    if any(d['content_ref'] not in targets for d in additions):raise ValueError('unrelated delivery added')
    receipt=dict(version=version,model_receipt=model_receipt,result=result,replaced=[a['id'] for a,b in changes])
    dump=lambda x:json.dumps(x,ensure_ascii=False,sort_keys=True)
    with index.db:
        index.db.execute('CREATE TABLE IF NOT EXISTS source_repair_receipts(id TEXT PRIMARY KEY,version TEXT,payload TEXT)')
        index.db.execute('INSERT INTO source_repair_receipts VALUES(?,?,?)',(digest(receipt),version,dump(receipt)))
        for a,b in changes:
            index.db.execute('UPDATE event SET payload=? WHERE version=? AND id=?',(dump(dict(a,status='superseded_source_repair',replacement=b['id'])),version,a['id']))
            index.db.execute('INSERT INTO event VALUES(?,?,?,?)',(version,b['id'],b['content'],dump(b)))
            for e in b['evidence']:index.db.execute('INSERT OR IGNORE INTO source_index VALUES(?,?,?,?)',(version,'event',b['id'],e['source']))
            for ctx in b['time_context']:index.db.execute('INSERT OR IGNORE INTO links VALUES(?,?,?,?,?,?)',(version,'environment',ctx['phase'],'event',b['id'],'source_stage_association'))
        # Refresh only affected scene membership; keep immutable source snapshots.
        replaced={a['id'] for a,b in changes}
        for scene in index.browse(version,'scene'):
            payload=deepcopy(scene['payload']);members=[x for x in payload['member_ids'] if x not in replaced]
            for a,b in changes:
                if any(scene['id']=='scene:'+ctx['phase'] for ctx in b['time_context']):members.append(b['id'])
            order={n['id']:pos for pos,n in enumerate(result['nodes'])}
            members=sorted(set(members),key=lambda x:order.get(x,10**9))
            if members==payload['member_ids']:continue
            payload['member_ids']=members
            payload['temporal_constraints']=[dict(event=n['id'],contexts=n.get('time_context',[]),notes=n.get('temporal_notes',[])) for n in result['nodes'] if n['id'] in members]
            index.db.execute('UPDATE scene SET body=?,payload=? WHERE version=? AND id=?',('\n'.join(index.get(version,'event',x)['content'] for x in members),dump(payload),version,scene['id']))
            for x in replaced:
                index.db.execute('DELETE FROM links WHERE version=? AND ((from_layer=? AND from_id=? AND to_layer=? AND to_id=?) OR (from_layer=? AND from_id=? AND to_layer=? AND to_id=?))',(version,'scene',scene['id'],'event',x,'event',x,'scene',scene['id']))
            for a,b in changes:
                if b['id'] not in members:continue
                for e in b['evidence']:index.db.execute('INSERT OR IGNORE INTO source_index VALUES(?,?,?,?)',(version,'scene',scene['id'],e['source']))
                index.db.execute('INSERT OR IGNORE INTO links VALUES(?,?,?,?,?,?)',(version,'scene',scene['id'],'event',b['id'],'existing_group_member'))
                index.db.execute('INSERT OR IGNORE INTO links VALUES(?,?,?,?,?,?)',(version,'event',b['id'],'scene',scene['id'],'existing_group_membership'))
        for d in additions:
            index.db.execute('INSERT INTO acquisition VALUES(?,?,?,?)',(version,d['id'],d['content'],dump(d)))
            index.db.execute('INSERT OR IGNORE INTO links VALUES(?,?,?,?,?,?)',(version,'event',d['content_ref'],'acquisition',d['id'],'projection_reference'))
    refresh_process_index(index,version)
    index._ensure_reference_index(version,result)
    return True
