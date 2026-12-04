"""Context reference tasks on the existing stage-three evidence loop.

Retrieval supplies candidates. Only a source-bound stage-three decision installs
identity; it never edits acquired content or character name knowledge.
"""
from copy import deepcopy
from .bound_evidence_loop import BoundEvidenceLoop, run_bound_loop
from .semantic_export_r74 import third_stage_scopes
from .semantic_materials_r74 import accept
from .nearby_references import add_context_binding, stable


class ReferenceLinking(BoundEvidenceLoop):
    def __init__(self, result, extraction, *, semantic=None, confirmed=()):
        self.result=deepcopy(result)
        if result['archive'].get('context_binding_reviews'):
            refreshed=accept(result['archive'],result['raw_output'])
            refreshed['stage_three_binding_receipts']=deepcopy(result.get('stage_three_binding_receipts',[]))
            self.result=refreshed
            result=refreshed
        scopes=third_stage_scopes(result,extraction)
        self.node_keys={n['id']:next((k for k,v in scopes.items() if k.endswith(n['id'])),None) for n in result['nodes']}
        # Keep raw source available even when stage two omitted an introduction.
        self.source_keys={}
        for u in result['archive']['units']:
            if u.get('temporary_scope'):continue
            sid=stable('source-scope',[extraction,u['id']])
            self.source_keys[u['id']]=sid
            scopes[sid]=dict(id=sid,content=u['text'],source_refs=[dict(source=u['id'],start=0,end=len(u['text']),quote=u['text'])],kind='source_only')
        super().__init__(scopes,{},confirmed,semantic=semantic)
        self.tasks={};self.reused=[]
        for ref in result['archive'].get('contextual_references',[]):
            uses=[]
            for node in result['nodes']:
                for field in ('owners','acquisitions'):
                    for rel in node[field]:
                        if rel.get('context_reference')==ref['id']:
                            uses.append(dict(field=field,content=rel.get('content',node['content']),context=node['content'],
                                             scope=self.node_keys[node['id']],modes=rel['labels']))
            if not uses:continue
            if ref['binding_status']=='bound':
                self.reused.append(deepcopy(ref));continue
            query='\n'.join([ref['surface'],*[u['field']+'：'+u['content']+'；上下文：'+u['context'] for u in uses]])
            self.tasks[ref['id']]=dict(kind='reference_connection',protocol='typed-reference-v1',source_role_semantics='uses.field表示既有材料中的作用，不是本轮操作；本轮连接已有局部引用',reference=deepcopy(ref),uses=uses,query=query,
                question='沿用已有行为归属与取得范围，先理解待接关系：人物同一按原文连接另一主体或局部指称；群体成员按原文连接其各个成员，成员自身身份尚待接也可引用。目录局部引用已登记，unestablished只表示外部身份关系未接。仅自指不新增同一关系。系统连接保留角色当时称呼及正文。',
                decision_fields=dict(connection_kind='same_entity/group_members：同一对象选一个目标；群体列成员；局部引用可作目标',status='connected/rejected/unresolved',members='已登记主体或局部指称ID列表',evidence_ids='已读取证据句柄',reused_edges='已沿链读取的确认边',reason='简短证据说明'))

    def prepare_wire(self,payload):
        from .continuous_reference_wire import build
        return build(self,payload)

    def tool(self,call):
        if call['tool']=='entities':
            # A tool lookup, not an identity decision or a name delivery to roles.
            return dict(reused=False,result=deepcopy(self.result['archive']['entities']) + [dict(id=r['id'],names=[r['surface']],kind='local_reference',scope=deepcopy(r['scope']),status=r['binding_status'],registration_status='registered_local_reference',status_meaning='外部身份连接状态；局部引用本身已登记、可作为连接目标',source_refs=[deepcopy(p) for o in r['occurrences'] for p in o['source_refs']]) for r in self.result['archive'].get('contextual_references',[])])
        return super().tool(call)

    def prepare(self,task_id):
        task=self.tasks[task_id]
        nearby=[self.tool(dict(tool='read',id=sid,radius=2)) for sid in dict.fromkeys(u['scope'] for u in task['uses']) if sid]
        source_ids=list(dict.fromkeys(r['source'] for o in task['reference']['occurrences'] for r in o['source_refs']))
        source_context=[self.tool(dict(tool='read',id=self.source_keys[uid],radius=2)) for uid in source_ids if uid in self.source_keys]
        retrieved=self.tool(dict(tool='search',query=task['query']))
        identity_query=task['reference']['surface']+'：这个称呼对应哪些人物？人物的身份、介绍、称呼和群体成员。'
        identity_retrieval=self.tool(dict(tool='search',query=identity_query))
        return self.assemble_packet(task_id,dict(nearby=nearby,source_context=source_context,retrieval=retrieved,identity_retrieval=identity_retrieval))

    def assemble_packet(self, task_id, cached):
        """Reuse retrieval but restore complete existing source-stage context.

        Stage adjacency supports reading only, never identity or causal truth.
        Cached material IDs may change after a local owner correction; evidence
        plus content binds them back without a model call.
        """
        task=self.tasks[task_id];ids=[];local_units=set()
        def visit(value, local=False):
            if isinstance(value,dict):
                if 'sources' in value and 'id' in value:
                    sid=value['id']
                    if sid not in self.scopes:
                        refs=[{k:v for k,v in r.items() if k not in {'proof_id'}} for r in value['sources']]
                        matches=[k for k,v in self.scopes.items() if v['content']==value['content'] and v['source_refs']==refs]
                        if len(matches)!=1:raise ValueError('cached material no longer binds uniquely')
                        sid=matches[0]
                    ids.append(sid)
                    if local:local_units.update(r['source'] for r in self.scopes[sid]['source_refs'])
                for key,v in value.items():visit(v,local or key in {'nearby','source_context'})
            elif isinstance(value,list):
                for v in value:visit(v,local)
        visit(cached)
        local_units.update(r['source'] for o in task['reference']['occurrences'] for r in o['source_refs'])
        stages=[];expanded=set(local_units)
        for scene in self.result['archive'].get('scenes',[]):
            for phase in scene.get('phases',[]):
                if local_units.intersection(phase['units']):
                    expanded.update(phase['units']);stages.append(phase['id'])
        ordered=[u['id'] for u in self.result['archive']['units'] if u['id'] in expanded and u['id'] in self.source_keys]
        ids.extend(self.source_keys[u] for u in ordered)
        materials=self.read(list(dict.fromkeys(ids)))
        return dict(task=deepcopy(task),materials=materials,entities=self.tool(dict(tool='entities'))['result'],
                    confirmed_references=deepcopy(self.reused),
                    context_receipt=dict(method='existing_stage_boundary',phases=stages,units=ordered,
                                         additional_units=[u for u in ordered if u not in local_units],
                                         semantics='reading_context_not_identity_confirmation'))

    def accept(self,data,tasks,*,final=False):
        data=deepcopy(data)
        for row in data.get('decisions',{}).values():
            if isinstance(row,dict) and row.get('status') in {'same_entity','group_members'}:
                original=deepcopy(row)
                row.clear()
                row.update(status='unresolved',members=[],reason='local protocol: relationship type supplied instead of decision status',
                    evidence_ids=[],reused_edges=[],local_disposition='decision_status_missing',original_decision=original)
        result=super().accept(data,tasks,final=final)
        known={e['id'] for e in self.result['archive']['entities']} | {r['id'] for r in self.result['archive'].get('contextual_references',[])}
        for key,row in result['decisions'].items():
            if key not in self.tasks:raise ValueError('unknown reference task')
            if row['status']=='connected':
                members=row.get('members')
                if not isinstance(members,list) or not members or not all(isinstance(m,str) and m in known for m in members):
                    raise ValueError('connected reference requires existing member IDs')
                relation=row.get('connection_kind')
                if tasks[key].get('protocol')=='typed-reference-v1' and (relation not in {'same_entity','group_members'} or (relation=='same_entity' and len(members)!=1)):
                    original=deepcopy(row)
                    row.update(status='unresolved',members=[],local_disposition='connection_kind_unselected_or_invalid',original_decision=original)
                    continue
                if key in members:
                    # Keep the model proposal, but a self target establishes no
                    # new connection. Do not reject unrelated valid decisions.
                    original=deepcopy(row)
                    row.update(status='unresolved',members=[],local_disposition='self_reference_no_new_connection',original_decision=original)
        return result

    def apply(self,data, *, tasks=None):
        # Validate at this boundary too: fabricated proof handles cannot be installed.
        checked=self.accept(data,self.tasks if tasks is None else tasks,final=True)
        archive=deepcopy(self.result['archive']);receipts=[]
        for tid,row in checked['decisions'].items():
            if row['status']!='connected':continue
            task=self.tasks[tid];refs=[]
            for proof in row['evidence']:
                refs.append({k:proof[k] for k in ('source','start','end','quote')})
            archive=add_context_binding(archive,aliases=[task['reference']['surface']],members=row['members'],
                scope=task['reference']['scope'],evidence=refs,status='confirmed',relation_kind=row.get('connection_kind'))
            receipts.append(dict(task=tid,decision=deepcopy(row),binding=archive['context_bindings'][-1]['id']))
        replay=accept(archive,self.result['raw_output'])
        replay['stage_three_binding_receipts']=deepcopy(self.result.get('stage_three_binding_receipts',[]))+receipts
        return replay

    def run(self, invoke, *, max_calls=3):
        """Use the existing stage-three invocation budget, never an audit pass."""
        if not self.tasks:
            return dict(result=deepcopy(self.result),loop=dict(status='reused',decisions={},metrics=[]))
        initial={tid:self.prepare(tid) for tid in self.tasks}
        outcome=run_bound_loop(self,self.tasks,initial,invoke,max_calls=max_calls)
        updated=self.apply(dict(calls=[],decisions=outcome['decisions']))
        return dict(result=updated,loop=outcome)
