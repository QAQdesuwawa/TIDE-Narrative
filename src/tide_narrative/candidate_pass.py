"""A bounded comparison pass can finish while the story gap remains open."""
import json
from copy import deepcopy
from .pipeline import digest


def pause_decisions(data):
    if data.get('calls'):return {}
    paused={}
    for tid,row in data.get('decisions',{}).items():
        returned_partial=row.get('local_disposition')=='partial_connections_gap_open'
        returned_unresolved=row.get('status')=='unresolved' and not row.get('local_disposition')
        if not (returned_partial or returned_unresolved) or not row.get('reason'):continue
        pending=any(o.get('status')=='pending' for o in row.get('outcomes',[]))
        paused[tid]=dict(status='local_binding_pending' if pending else 'candidate_page_assessed',
            global_complete=False,decision=deepcopy(row))
    return paused


def fingerprint(loop,task):
    candidates=loop.read_candidates(task)
    ids=[task['target'],*candidates]
    # Explicit source/member context may not be an eligible endpoint of this
    # task, but it still changes the evidence supplied for this page.
    context=sorted(set(getattr(loop,'candidate_windows',{}).get(digest(task),[]))-set(ids))
    ids.extend(s for s in context if s in loop.scopes)
    scope=set(ids)
    # Only inputs relevant to this page reopen it; an unrelated new chapter
    # or a different task reading a proof does not invalidate its judgment.
    edges=sorted((e['id'],e['earlier'],e['later'],e['relation']) for e in loop.confirmed
        if e['earlier'] in scope or e['later'] in scope)
    return digest(dict(task=task,candidates=sorted(candidates),
        materials={sid:loop.scopes[sid] for sid in ids if sid in loop.scopes},confirmed=edges))


def save(loop,tasks,assessments):
    with loop.index.db:
        loop.index.db.execute('CREATE TABLE IF NOT EXISTS candidate_pass_receipts (id TEXT PRIMARY KEY,task_id TEXT,fingerprint TEXT,payload TEXT)')
        for tid,assessment in assessments.items():
            if assessment['status']!='candidate_page_assessed':continue
            fp=fingerprint(loop,tasks[tid])
            row={k:deepcopy(v) for k,v in assessment.items() if k not in {'id','task','fingerprint','reused'}}
            row.update(task=deepcopy(tasks[tid]),fingerprint=fp)
            rid='candidate-pass:'+digest([tid,row])
            row['id']=rid
            loop.index.db.execute('INSERT OR IGNORE INTO candidate_pass_receipts VALUES (?,?,?,?)',
                (rid,tid,fp,json.dumps(row,ensure_ascii=False)))


def cached(loop,tasks):
    if not loop.index.db.execute("SELECT 1 FROM sqlite_master WHERE name='candidate_pass_receipts'").fetchone():return {}
    result={}
    for tid,task in tasks.items():
        row=loop.index.db.execute('SELECT payload FROM candidate_pass_receipts WHERE task_id=? AND fingerprint=? ORDER BY rowid DESC LIMIT 1',
            (tid,fingerprint(loop,task))).fetchone()
        if row:result[tid]=dict(json.loads(row[0]),reused=True)
    return result


def advance_pages(loop,tasks,assessments):
    """Archive judged pages and move only to already-ranked unread candidates."""
    advanced={}
    for tid,assessment in assessments.items():
        if assessment.get('status')!='candidate_page_assessed' or tid not in tasks:continue
        task=tasks[tid];token=digest(task)
        queue=getattr(loop,'candidate_queues',{}).get(token,[])
        current=getattr(loop,'candidate_windows',{}).get(token,[])
        positions=[queue.index(s) for s in current if s in queue]
        if not positions:continue
        offset=max(positions)+1
        page=queue[offset:offset+getattr(loop,'candidate_page_size',4)]
        if not page:continue
        save(loop,{tid:task},{tid:assessment})
        loop.candidate_windows[token]=page
        if not hasattr(loop,'candidate_page_calls'):loop.candidate_page_calls={}
        following=offset+len(page)
        loop.candidate_page_calls[token]=(dict(tool='navigate',task_id=tid,id=task['target'],candidate_offset=following)
                                          if following<len(queue) else None)
        loop.read([task['target'],*page])
        advanced[tid]=dict(previous_page=current,next_page=page,offset=offset,
                           reason='assessed_page_reused_next_ranked_page')
    return advanced
