"""Source handles and a reserved finalization slot for evidence investigations."""
from copy import deepcopy
from .evidence_loop import EvidenceLoop
from .pipeline import digest

def normalize_envelope(data):
    if isinstance(data,dict) and {'calls','decisions'}<=set(data):
        # These are echoed local controls, not model authority over the loop.
        data={k:v for k,v in data.items() if k not in {'phase','remaining_investigation_calls'}}
    if isinstance(data,dict) and data.get('type')=='json_object' and set(data)<={'type','calls','decisions'}:
        data={k:v for k,v in data.items() if k!='type'}
    if isinstance(data,dict) and set(data)=={'decisions'} and isinstance(data['decisions'],dict) and data['decisions']:
        data=dict(data,calls=[])
    if isinstance(data,dict) and set(data)=={'calls'} and isinstance(data['calls'],list) and data['calls']:
        data=dict(data,decisions={})
    return data


class BoundEvidenceLoop(EvidenceLoop):
    def __init__(self,*args,**kwargs):
        super().__init__(*args,**kwargs)
        self.proofs={};self.followed=set()

    def checkpoint(self,tasks,history):
        return deepcopy(dict(source_digest=digest(self.scopes),tasks=tasks,history=history,
            proofs=self.proofs,followed=sorted(self.followed),rankings=self.rankings))

    def restore_checkpoint(self,state,tasks):
        if state['source_digest']!=digest(self.scopes):raise ValueError('checkpoint source changed')
        if any(state['tasks'].get(k)!=v for k,v in tasks.items()):raise ValueError('checkpoint task changed')
        # Rebuild proof authority from unchanged local sources, never from a
        # search preview or an unvalidated old model proposal.
        self.read(list(dict.fromkeys(p['id'] for p in state['proofs'].values())))
        if any(self.proofs.get(k)!=v for k,v in state['proofs'].items()):raise ValueError('checkpoint proof changed')
        if not set(state['followed'])<={e['id'] for e in self.confirmed}:raise ValueError('checkpoint chain missing')
        self.followed.update(state['followed']);self.rankings.update(deepcopy(state['rankings']))
        return deepcopy(state['history'])

    def read(self,ids):
        rows=super().read(ids)
        for row in rows:
            sources=[]
            for index,ref in enumerate(row.pop('source_refs')):
                key='P'+digest([row['id'],index,ref])[:24]
                self.proofs[key]=dict(id=row['id'],source_index=index,**deepcopy(ref))
                sources.append(dict(proof_id=key,**deepcopy(ref)))
            row['sources']=sources
            row['chain_access']=[dict(edge_id=e['id'],other=e['later'] if row['id']==e['earlier'] else e['earlier'],
                status='confirmed',tool=dict(tool='follow',id=row['id'])) for e in self.confirmed if row['id'] in (e['earlier'],e['later'])]
        return rows

    def tool(self,call):
        result=super().tool(call)
        if call['tool']=='follow':self.followed.update(e['id'] for e in result['result']['edges'])
        return result

    def accept(self,data,tasks,*,final=False):
        data=normalize_envelope(data)
        # A decision-only reply has no tool requests; restore only the empty
        # transport list. Evidence, targets and completion still validate below.
        if isinstance(data,dict) and set(data)=={'decisions'} and isinstance(data['decisions'],dict) and data['decisions']:
            data=dict(data,calls=[])
        if set(data)!={'calls','decisions'} or not isinstance(data['calls'],list) or not isinstance(data['decisions'],dict):raise ValueError('bound loop shape')
        if not set(data['decisions'])<=set(tasks):raise ValueError('unknown/already completed task')
        if final and data['calls']:raise ValueError('finalization cannot request more tools')
        if data['calls'] and data['decisions']:raise ValueError('finish or investigate, not both')
        out=deepcopy(data)
        for row in out['decisions'].values():
            if row['status'] not in {'connected','rejected','unresolved'} or not row.get('reason'):raise ValueError('decision shape')
            ids=row['evidence_ids'];edges=row.setdefault('reused_edges',[])
            if not isinstance(ids,list) or not isinstance(edges,list):raise ValueError('evidence list')
            if row['status']!='unresolved' and not ids:raise ValueError('missing evidence')
            if any(p not in self.proofs for p in ids):raise ValueError('unread proof handle')
            if not set(edges)<=self.followed:raise ValueError('chain not retrieved')
            row['evidence']=[deepcopy(self.proofs[p]) for p in dict.fromkeys(ids)]
            row['reused_chain_records']=[deepcopy(e) for e in self.confirmed if e['id'] in edges]
            row['authority']='system_connection_proposal_not_character_knowledge'
        return out


def run_bound_loop(loop,tasks,initial,invoke,max_calls=3,*,reserve_finalization=True,checkpoint=None):
    """invoke(payload, validator, round) owns durable model request/response I/O."""
    if max_calls<(2 if reserve_finalization else 1):raise ValueError('insufficient call slots')
    completed={};history=loop.restore_checkpoint(checkpoint,tasks) if checkpoint else [];metrics=[];budget_receipts=[];assessments={}
    for turn in range(max_calls):
        active={k:v for k,v in tasks.items() if k not in completed and k not in assessments}
        if not active:break
        # Read availability is not semantic completion and cannot close tools.
        reserve=reserve_finalization
        final=reserve and turn==max_calls-1
        payload=dict(tasks=active,initial_material=initial,history=history,phase='finalize' if final else 'investigate',
                     remaining_investigation_calls=max_calls-turn-int(reserve),character_memory_write_enabled=False)
        wire=loop.prepare_wire(payload) if hasattr(loop,'prepare_wire') else payload
        from .request_budget import RequestBudgetExceeded
        try:
            data,metric=invoke(wire,lambda d:loop.accept(d,active,final=final),turn)
        except RequestBudgetExceeded as exc:
            budget_receipts.append(exc.receipt)
            break
        metrics.append(metric)
        completed.update({k:v for k,v in data['decisions'].items() if not v.get('local_disposition')})
        results=[dict(call=c,**loop.tool(c)) for c in data['calls']]
        entry=dict(decisions=data['decisions'],tool_results=results)
        if hasattr(loop,'feedback'):
            entry['local_feedback']=loop.feedback({k:v for k,v in tasks.items() if k not in completed})
        history.append(entry)
        if hasattr(loop,'pause_candidate_pass'):
            assessments.update(loop.pause_candidate_pass(data))
        if turn+1<max_calls and not final and hasattr(loop,'index'):
            from .candidate_pass import advance_pages
            advanced=advance_pages(loop,tasks,assessments)
            if advanced:
                entry['local_page_advances']=advanced
                for tid in advanced:
                    assessments.pop(tid,None);completed.pop(tid,None)
        if len(completed)==len(tasks):break
        # A repeated tool is served from cache, then the next call can finalize.
        if final:break
    return dict(status='completed' if len(completed)==len(tasks) else 'pending',decisions=completed,
                stop_reason='completed' if len(completed)==len(tasks) else ('input_budget' if budget_receipts else
                    ('local_binding_pending' if any(r['status']=='local_binding_pending' for r in assessments.values()) else
                     ('candidate_page_assessed' if assessments else 'budget_exhausted'))),
                page_assessments=assessments,
                input_budget_receipts=budget_receipts,
                checkpoint=loop.checkpoint(tasks,history),
                pending=[k for k in tasks if k not in completed],history=history,metrics=metrics,
                followed_edges=sorted(loop.followed),character_memory_updated=False)
