"""Per-edge submission with independently durable parent-gap coverage."""
import json
from copy import deepcopy
from .pipeline import digest
from .receipt_validity import invalid,stored


def status_view(loop,task,value):
    """Project local facts without promoting a related edge to task coverage."""
    target=task['target'];scope={target}
    node=loop.scopes.get(target,{})
    if node.get('layer')=='scene':
        version=json.loads(target)[0]
        scope.update(json.dumps([version,'event',m],ensure_ascii=False) for m in node['metadata'].get('member_ids',[]))
    blocked=invalid(loop.index)
    related={e['id']:dict(id=e['id'],from_id=e['earlier'],to_id=e['later'],relation=e['relation'])
        for e in loop.confirmed if e['id'] not in blocked and
        {e['earlier'],e['later']}.intersection(scope) and e['relation'] in task['allowed_relations']}
    proposal=value.get('proposal',{})
    judged=bool(proposal.get('reason') or proposal.get('connections') or proposal.get('remaining') or proposal.get('reused_edges'))
    if any(r['status']=='pending' for r in value.get('outcomes',[])):
        coverage='binding_pending'
    elif value.get('invalid_receipts'):coverage='dependency_invalidated'
    elif value.get('complete'):coverage='complete'
    elif proposal.get('coverage')=='complete' and proposal.get('remaining')==[]:
        coverage='declared_complete_not_established'
    else:coverage='open'
    return dict(judgment_state='assessed' if judged else 'not_established',
        judgment_reason=proposal.get('reason'),
        submitted_connection_count=len(proposal.get('connections',[])),
        declared_coverage=proposal.get('coverage','unspecified'),coverage_state=coverage,
        related_connections=list(related.values()),
        reusable_elsewhere_receipt_ids=[rid for rid in related if rid not in value.get('receipt_ids',[])],
        temporal_connection_ids=[rid for rid,e in related.items() if e['relation'] in ('after','continues')],
        reference_connection_ids=[rid for rid,e in related.items() if e['relation']=='event_reference'])


def progress(loop,tid,task):
    if not loop.index.db.execute("SELECT 1 FROM sqlite_master WHERE name='connection_gap_progress'").fetchone():return None
    row=loop.index.db.execute('SELECT payload FROM connection_gap_progress WHERE task_id=? ORDER BY rowid DESC LIMIT 1',(tid,)).fetchone()
    if not row:return None
    value=json.loads(row[0])
    if value['task']!=task:return None
    blocked=invalid(loop.index);present={r['id'] for r in stored(loop.index)}|{e['id'] for e in loop.confirmed}
    value['invalid_receipts']=[r for r in value['receipt_ids'] if r in blocked or r not in present]
    if value['invalid_receipts']:value['complete']=False
    value['state']=status_view(loop,task,value)
    return value


def migrate_confirmed_boundary(loop,tid,task):
    """Explicit maintenance entry: reuse an already confirmed chapter boundary."""
    a=task.get('previous_navigation');b=task['target']
    if not a or json.loads(a)[0]==json.loads(b)[0]:raise ValueError('not a chapter boundary')
    va,vb=json.loads(a)[0],json.loads(b)[0]
    if loop.versions.index(vb)!=loop.versions.index(va)+1:raise ValueError('not consecutive chapters')
    valid={r['id'] for r in stored(loop.index)}-set(invalid(loop.index))
    edges=[e for e in loop.confirmed if e['earlier']==a and e['later']==b
        and e['relation'] in ('after','continues') and e['id'] in valid]
    if not edges:raise ValueError('no confirmed temporal boundary')
    current=progress(loop,tid,task)
    if current and current['complete']:return current
    if current and (current.get('remaining') or any(x['status']=='pending' for x in current.get('outcomes',[]))):
        raise ValueError('existing unresolved coverage requires explicit review')
    ids=[e['id'] for e in edges]
    row=dict(task=deepcopy(task),proposal=dict(connections=[],reused_edges=ids,coverage='complete',remaining=[],
        reason='author-authorized migration of confirmed chapter boundary'),receipt_ids=ids,
        outcomes=[dict(status='accepted',receipt_id=rid,reused=True) for rid in ids],
        complete=True,coverage='complete',remaining=[],
        authority='local_confirmed_boundary_migration',coverage_scope=dict(from_id=a,to_id=b,scope='chapter_boundary_only_not_whole_scene'))
    row['state']=status_view(loop,task,row)
    with loop.index.db:
        loop.index.db.execute('CREATE TABLE IF NOT EXISTS connection_gap_progress (id TEXT PRIMARY KEY,task_id TEXT,payload TEXT)')
        loop.index.db.execute('INSERT OR IGNORE INTO connection_gap_progress VALUES (?,?,?)',
            ('gap-progress:'+digest([tid,row]),tid,json.dumps(row,ensure_ascii=False)))
    return row


def execute(loop,tid,task,proposal):
    from .local_connection_interface import comparison_packet
    packet=comparison_packet(loop,{tid:task})[tid]
    target_scope={task['target'],*packet['selectable_children'].get(task['target'],[])}
    # Tools may have expanded non-adjacent candidates since initial assembly.
    allowed=set(loop.seen)|target_scope
    children=packet['selectable_children']
    allowed.update(s for values in children.values() for s in values)
    connections=proposal.get('connections')
    if not isinstance(connections,list):raise ValueError('connections must be a list')
    coverage=proposal.get('coverage','unspecified');remaining=proposal.get('remaining')
    if coverage not in ('complete','partial','unspecified'):raise ValueError('unknown coverage')
    old=progress(loop,tid,task);ids=[r for r in (old or {}).get('receipt_ids',[]) if r not in (old or {}).get('invalid_receipts',[])]
    outcomes=[]
    selected=proposal.get('reused_edges',[])
    if not isinstance(selected,list):raise ValueError('reused_edges must be a list')
    visible={e['id']:e for e in status_view(loop,task,{})['related_connections']}
    authoritative={r['id'] for r in stored(loop.index)}|{e['id'] for e in loop.confirmed if e.get('authority')=='inherited_stage_constraint'}
    for rid in dict.fromkeys(selected):
        if rid not in visible or rid not in authoritative:
            outcomes.append(dict(status='pending',receipt_id=rid,reason='selected reuse is unavailable, invalid or outside target scope'))
            continue
        if rid not in ids:ids.append(rid)
        outcomes.append(dict(status='accepted',receipt_id=rid,reused=True,selection='explicit_parent_reuse'))
    for number,edge in enumerate(connections):
        try:
            a,b=edge['from_id'],edge['to_id']
            if not {a,b}<=allowed or not {a,b}.intersection(target_scope):raise ValueError('edge outside selected target/material scope')
            if edge.get('status','connected')!='connected':raise ValueError('edge proposal must explicitly connect or remain in remaining list')
            if edge['relation'] not in task['allowed_relations']:raise ValueError('relation outside parent task')
            d=dict(edge,status='connected')
            child=dict(task,target=b,parent_gap=tid,selected_target_scope=sorted(target_scope))
            child_id='gap-edge:'+digest([tid,a,b,d['relation']])
            # Reuse exact active edges rather than asking the model to prove them again.
            existing=next((e for e in loop.confirmed if e['earlier']==a and e['later']==b and e['relation']==d['relation']),None)
            if existing and (existing.get('authority')=='inherited_stage_constraint' or existing['id'] in {r['id'] for r in stored(loop.index)}):
                rid=existing['id'];reused=True
            else:
                checked=loop.accept(dict(calls=[],decisions={child_id:d}),{child_id:child})['decisions']
                rid=loop.commit({child_id:child},checked)[0]['id'];reused=False
            if rid in invalid(loop.index):raise ValueError('submitted receipt remains invalidated')
            if rid not in ids:ids.append(rid)
            outcomes.append(dict(index=number,status='accepted',receipt_id=rid,reused=reused))
        except (KeyError,TypeError,ValueError) as exc:
            outcomes.append(dict(index=number,status='pending',reason=str(exc),proposal=deepcopy(edge)))
    complete=(coverage=='complete' and remaining==[] and bool(ids)
        and all(r['status']=='accepted' for r in outcomes))
    row=dict(task=deepcopy(task),proposal=deepcopy(proposal),receipt_ids=ids,outcomes=outcomes,
        complete=complete,coverage=coverage,remaining=remaining,authority='model_declared_coverage_with_local_edge_validation')
    row['state']=status_view(loop,task,row)
    with loop.index.db:
        loop.index.db.execute('CREATE TABLE IF NOT EXISTS connection_gap_progress (id TEXT PRIMARY KEY,task_id TEXT,payload TEXT)')
        loop.index.db.execute('INSERT OR IGNORE INTO connection_gap_progress VALUES (?,?,?)',
            ('gap-progress:'+digest([tid,row]),tid,json.dumps(row,ensure_ascii=False)))
    # Model echo of transport feedback is not local control authority.
    result={k:v for k,v in proposal.items() if k not in ('local_disposition','receipt_ids','outcomes','multi_connection','status')}
    result.update(status='connected' if complete else 'unresolved',multi_connection=True,
        receipt_ids=ids,outcomes=outcomes,coverage=coverage,state=row['state'])
    if not complete:result['local_disposition']='partial_connections_gap_open'
    return result
