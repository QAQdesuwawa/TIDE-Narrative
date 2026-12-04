"""Scene adapter for the existing evidence loop; immutable source, durable receipts."""
import json
from copy import deepcopy
from .bound_evidence_loop import BoundEvidenceLoop
from .pipeline import digest

def key(version,layer,id):return json.dumps([version,layer,id],ensure_ascii=False)

def candidate_versions(task):return task.get('candidate_versions',task.get('prior_versions',[]))

def normalize_identity_endpoints(decision,task):
    row=deepcopy(decision)
    if (task.get('kind')=='identity' and row.get('status')=='connected'
            and row.get('relation')=='same_entity' and row.get('from_id')==task['target']
            and row.get('to_id')!=task['target']):
        row.setdefault('returned_endpoint_ids',{k:row[k] for k in ('from_id','to_id')})
        row['from_id'],row['to_id']=row['to_id'],row['from_id']
        row['endpoint_normalization']='symmetric_same_entity_target_orientation'
    return row

class SceneLinking(BoundEvidenceLoop):
    def __init__(self,index,versions,*,semantic=None,search_versions=None):
        self.index=index;self.versions=list(dict.fromkeys(versions));scopes={};confirmed=[]
        index.db.execute('CREATE TABLE IF NOT EXISTS scene_decisions (id TEXT PRIMARY KEY, task TEXT, payload TEXT)')
        index.db.commit()
        self.retrieval_policy=None
        for version in self.versions:
            snapshot=index.db.execute('SELECT payload FROM snapshots WHERE version=?',(version,)).fetchone()
            if snapshot is None:raise KeyError(version)
            snapshot_data=json.loads(snapshot[0])
            if snapshot_data.get('protocol')=='role-source-index-v1':
                self.retrieval_policy='typed_multiroute_v1'
            archive=snapshot_data['archive'];units={u['id']:u for u in archive['units']}
            for unit in archive['units']:
                sid=key(version,'source',unit['id'])
                scopes[sid]=dict(id=sid,content=unit['text'],layer='source',metadata={},source_refs=[dict(version=version,source=unit['id'],start=0,end=len(unit['text']),quote=unit['text'])])
            for layer in ('world','environment','scene','event','person'):
                for row in index.browse(version,layer):
                    sid=key(version,layer,row['id']);p=row['payload'];refs=[]
                    if layer=='scene':
                        members=[index.get(version,'event',n) for n in p['member_ids']]
                        raw=[r for n in members for r in n.get('evidence',[])]
                    elif layer=='event':raw=p.get('evidence',[])
                    elif layer=='person':raw=p.get('source_refs',[])
                    elif layer=='environment':raw=[dict(source=u) for u in p['phase']['units']]
                    else:raw=[dict(source=u) for u in p.get('units',[])]
                    for r in raw:
                        u=units.get(r['source'])
                        if not u:continue
                        quote=r.get('quote',u['text']);start=r.get('start',0);end=r.get('end',len(u['text']))
                        original_location=None
                        if u['text'][start:end]!=quote:
                            if not quote or u['text'].count(quote)!=1:raise ValueError('stored source mismatch')
                            original_location=dict(start=start,end=end,method='unique_quote_within_bound_source_unit')
                            start=u['text'].index(quote);end=start+len(quote)
                        ref=dict(version=version,source=r['source'],start=start,end=end,quote=quote)
                        if original_location:ref['original_location']=original_location
                        if ref not in refs:refs.append(ref)
                    scopes[sid]=dict(id=sid,content=row['body'],source_refs=refs,layer=layer,metadata=p)
            for row in index.browse(version,'scene'):
                p=row['payload'];prev='scene:'+str(p['previous'])
                if p['relation_to_previous'] in ('after','before','overlaps') and key(version,'scene',prev) in scopes:
                    a=key(version,'scene',prev);b=key(version,'scene',row['id'])
                    relation=p['relation_to_previous']
                    if relation=='before':a,b=b,a
                    normalized='after' if relation in ('before','after') else 'overlaps'
                    confirmed.append(dict(id='inherited:'+digest([a,b] if normalized=='after' else [a,b,normalized]),
                        earlier=a,later=b,relation=normalized,authority='inherited_stage_constraint'))
        from .identity_catalog import catalog
        self.identity_endpoints,self.identity_aliases=catalog(index,self.versions)
        for sid,row in self.identity_endpoints.items():
            version=json.loads(sid)[0]
            snapshot=json.loads(index.db.execute('SELECT payload FROM snapshots WHERE version=?',(version,)).fetchone()[0])
            units={u['id']:u['text'] for u in snapshot['archive']['units']}
            normalized=[]
            for r in row['payload'].get('source_refs',[]):
                r=deepcopy(r);text=units[r['source']]
                if text[r['start']:r['end']]!=r['quote']:
                    if not r['quote'] or text.count(r['quote'])!=1:raise ValueError('stored source mismatch')
                    r['original_location']=dict(start=r['start'],end=r['end'],method='unique_quote_within_bound_source_unit')
                    r['start']=text.index(r['quote']);r['end']=r['start']+len(r['quote'])
                normalized.append(dict(r,version=version))
            scopes[sid]=dict(id=sid,content=row['body'],layer=row['layer'],metadata=deepcopy(row['payload']),
                source_refs=normalized)
        self.reused={}
        from .receipt_validity import invalid
        blocked=invalid(index)
        for tid,raw in index.db.execute('SELECT task,payload FROM scene_decisions ORDER BY rowid'):
            receipt=json.loads(raw);d=receipt['decision']
            if receipt['id'] in blocked:continue
            if d['status']=='connected' and d['from_id'] in scopes and d['to_id'] in scopes:
                self.reused[tid]=receipt
                confirmed.append(dict(id=receipt['id'],earlier=d['from_id'],later=d['to_id'],relation=d['relation'],authority='model_connected_source_bound',evidence=d['evidence']))
        allowed=set(self.versions if search_versions is None else search_versions)
        self.search_versions=allowed
        search_ids=[sid for sid,s in scopes.items() if s['layer']=='scene' and json.loads(sid)[0] in allowed]
        super().__init__(scopes,{},confirmed,semantic=semantic,search_ids=search_ids)

    def identity_tasks(self):
        tasks={}
        for sid in self.identity_endpoints:
            version=json.loads(sid)[0];n=self.versions.index(version)
            if n:
                tasks['identity:'+sid]=dict(target=sid,kind='identity',allowed_relations=['same_entity','group_members'],prior_versions=self.versions[:n],retrieval_layer='person',member_versions=self.versions[:n+1],protocol='current-typed-endpoint-v1',
                    identity_subject_type=self.scopes[sid]['metadata'].get('identity_subject_type','person' if self.scopes[sid]['layer']=='person' else 'unspecified'),
                    question='据原文连接已有局部指称。个体或物件可找较早同一对象；组合指称用group_members列已有成员，成员可在本章。类型未明保持未明；缺端点可检索source并登记有据局部引用。首次出现可未解，原主与后来行动者不按身体合并。')
        return tasks

    def process_tasks(self):
        """Expose unresolved stored phase seams; navigation does not imply after."""
        tasks={};previous_chapter=None
        from .source_repair import effective_snapshot
        for version in self.versions:
            snapshot=effective_snapshot(self.index,version)
            phases=[p for s in snapshot['archive'].get('scenes',[]) for p in s.get('phases',[])]
            available=[p for p in phases if key(version,'scene','scene:'+p['id']) in self.scopes]
            for pos,p in enumerate(available):
                target=key(version,'scene','scene:'+p['id'])
                previous=key(version,'scene','scene:'+str(p.get('previous')))
                if previous not in self.scopes:previous=previous_chapter if pos==0 else None
                if not previous or previous==target:continue
                if p.get('relation_to_previous') in ('after','before','overlaps') and previous in self.scopes:continue
                task=dict(kind='time_connection',target=target,
                    previous_navigation=previous,allowed_relations=['after','continues','event_reference'],
                    inherited_relation=p.get('relation_to_previous','unknown'),
                    navigation_is_temporal_evidence=False,completion_contract='explicit_scope_coverage',
                    task_scope=dict(kind='target_process_integration',
                        work_object='target_and_existing_children',
                        candidate_role='retrieval_entry_not_required_partner',
                        endpoint_policy='either_endpoint_touches_target_scope',
                        coverage='relevant_connections_of_target_in_available_evidence',
                        question='把目标过程接入已有材料，可接向任一有据候选或汇合处。排除相邻候选只结束该对比较；覆盖检查的是目标相关接续，已确认的直接复用。'))
                from .multi_connection_execution import progress
                tid='process-seam:'+target
                done=progress(self,tid,task)
                if not done or not done['complete']:tasks[tid]=task
            if available:previous_chapter=key(version,'scene','scene:'+available[-1]['id'])
        return tasks

    def bind_candidates(self,task,ids,*,origin,replace=False):
        """Task-scoped retrieval provenance, independent of the shared proof cache."""
        if not hasattr(self,'candidate_routes'):self.candidate_routes={}
        if replace:
            task_key=digest(task)
            self.candidate_routes[task_key]={}
            if not hasattr(self,'_fresh_candidate_routes'):self._fresh_candidate_routes=set()
            self._fresh_candidate_routes.add(task_key)
            for name in ('candidate_queues','candidate_windows','candidate_page_calls'):
                getattr(self,name,{}).pop(task_key,None)
        routes=self.candidate_routes.setdefault(digest(task),{})
        for sid in ids:
            if sid in self.scopes and sid!=task.get('target'):
                routes.setdefault(sid,[])
                if origin not in routes[sid]:routes[sid].append(origin)

    def bind_ranked_candidates(self,task,ids,*,origin,page_size=3):
        """Keep the complete ranking local and read only its first page."""
        if type(page_size) is not int or page_size<1:
            raise ValueError('positive candidate page size')
        self.candidate_page_size=page_size
        self.bind_candidates(task,ids,origin=origin,replace=True)
        ranked=self.read_candidates(task,all_routes=True)
        self.read([task['target'],*ranked[:page_size]])

    def checkpoint(self,tasks,history):
        state=super().checkpoint(tasks,history)
        state['candidate_routes']=deepcopy(getattr(self,'candidate_routes',{}))
        state['candidate_queues']=deepcopy(getattr(self,'candidate_queues',{}))
        state['candidate_windows']=deepcopy(getattr(self,'candidate_windows',{}))
        state['candidate_page_calls']=deepcopy(getattr(self,'candidate_page_calls',{}))
        return state

    def restore_checkpoint(self,state,tasks):
        history=super().restore_checkpoint(state,tasks)
        fresh=getattr(self,'_fresh_candidate_routes',set())
        for name in ('candidate_routes','candidate_queues','candidate_windows','candidate_page_calls'):
            current=getattr(self,name,{})
            restored=deepcopy(state.get(name,{}))
            for task_key in fresh:
                restored.pop(task_key,None)
                if task_key in current:restored[task_key]=deepcopy(current[task_key])
            setattr(self,name,restored)
        return history

    def pause_candidate_pass(self,data):
        from .candidate_pass import pause_decisions
        return pause_decisions(data)

    def read_candidates(self,task,*,all_routes=False):
        target=task.get('target')
        ids=getattr(self,'candidate_routes',{}).get(digest(task),{})
        if not all_routes:ids=getattr(self,'candidate_windows',{}).get(digest(task),ids)
        if task.get('kind')=='identity':
            return [s for s in ids if s!=target and s in self.identity_endpoints and json.loads(s)[0] in candidate_versions(task)]
        return [s for s in ids if s!=target and self.scopes[s]['layer'] in ('world','environment','scene','event')]

    def ready_to_close(self,tasks):
        # Availability is a transport condition, never semantic sufficiency.
        ids={p['id'] for p in self.proofs.values()}
        return bool(tasks) and all(t.get('target') in ids and self.read_candidates(t) for t in tasks.values())

    def identity_gap(self,task):
        target=task['target'];members={target};edges=set();changed=True
        while changed:
            changed=False
            for e in self.confirmed:
                if e['relation']!='same_entity':continue
                if members.intersection((e['earlier'],e['later'])):
                    edges.add(e['id']);old=len(members)
                    members.update((e['earlier'],e['later']));changed |= len(members)!=old
        allowed=set(candidate_versions(task))
        names={n for sid in members if sid in self.scopes for n in self.scopes[sid]['metadata'].get('names',[])}
        sources=[sid for sid,s in self.scopes.items() if s['layer']=='source' and json.loads(sid)[0] in allowed
            and any(n and n in s['content'] for n in names)]
        return dict(target=target,confirmed_component_size=len(members),confirmed_edge_ids=sorted(edges),
            candidate_versions=sorted(allowed),component_reaches_candidate_versions=any(json.loads(s)[0] in allowed for s in members),
            source_candidates=sources,source_candidates_establish_identity=False)

    def prepare_initial(self,tasks,initial):
        packet=deepcopy(initial);ids=[];comparisons={}
        source_keys=lambda sid:{(r.get('version'),r['source']) for r in self.scopes[sid]['source_refs']}
        for tid,task in tasks.items():
            target=task.get('target')
            if target not in self.scopes:continue
            ids.append(target);candidates=self.read_candidates(task,all_routes=True)
            supplied=packet.get('comparison_candidates',{}).get(tid,{}).get('candidate_ids',[])
            self.bind_candidates(task,supplied,origin='caller_retrieval_page')
            candidates.extend(supplied)
            ranked=list(dict.fromkeys(candidates))
            previous=task.get('previous_navigation')
            if previous in self.scopes:candidates.append(previous)
            if task.get('kind')=='identity':
                names=set(self.scopes[target]['metadata'].get('names',[]))
                for sid in self.identity_endpoints:
                    if sid!=target and json.loads(sid)[0] in candidate_versions(task) and names.intersection(self.scopes[sid]['metadata'].get('names',[])):
                        candidates.append(sid)
                # A connected process is a retrieval route, not permission to
                # eagerly read every reference in all of its scenes.
            candidates=list(dict.fromkeys(candidates))
            evidence={s:dict(name_match=bool(set(self.scopes[target]['metadata'].get('names',[])).intersection(self.scopes[s]['metadata'].get('names',[]))),
                shared_source=bool(source_keys(target).intersection(source_keys(s))),already_read=s in self.seen) for s in candidates}
            # The caller's ranked retrieval page is already ordered. Only new
            # field/navigation fallback candidates need a local ordering.
            candidates=ranked+sorted((s for s in candidates if s not in ranked),
                key=lambda s:(-int(evidence[s]['name_match']),-int(evidence[s]['shared_source']),s))
            # First page only; the remainder stays navigable, never silently lost.
            if not hasattr(self,'candidate_queues'):self.candidate_queues={}
            self.candidate_queues[digest(task)]=candidates
            limit=getattr(self,'candidate_page_size',4)
            if type(limit) is not int or limit<1:raise ValueError('positive candidate page size')
            window=getattr(self,'candidate_windows',{}).get(digest(task))
            candidates=candidates[:limit] if window is None else [s for s in window if s in candidates]
            self.bind_candidates(task,candidates,origin='initial_field_or_navigation_page')
            if not hasattr(self,'candidate_windows'):self.candidate_windows={}
            self.candidate_windows[digest(task)]=list(candidates)
            ids.extend(candidates)
            comparisons[tid]=dict(target=target,candidate_ids=candidates,ranking_evidence=evidence,authority='navigation_or_name_candidates_not_confirmed_relations')
            comparisons[tid]['ranking_evidence']={s:evidence[s] for s in candidates}
            comparisons[tid]['total_candidates']=len(self.candidate_queues[digest(task)])
            if len(self.candidate_queues[digest(task)])>limit:
                comparisons[tid]['next_page']=dict(tool='navigate',id=target,task_id=tid,candidate_offset=limit)
            if digest(task) in getattr(self,'candidate_page_calls',{}):
                comparisons[tid].pop('next_page',None)
                next_call=self.candidate_page_calls[digest(task)]
                if next_call:comparisons[tid]['next_page']=deepcopy(next_call)
        packet['material_navigation']=dict(nodes={t['target']:dict(layer=self.scopes[t['target']]['layer'],
            tool=dict(tool='navigate',id=t['target'])) for t in tasks.values() if t.get('target') in self.scopes},
            semantics='routes_remain_local_expand_on_demand_no_knowledge_grant')
        packet['comparison_candidates']=comparisons
        from .local_connection_interface import comparison_packet
        packet['identity_connection_gaps']={tid:self.identity_gap(t) for tid,t in tasks.items() if t.get('kind')=='identity'}
        for tid,gap in packet['identity_connection_gaps'].items():
            sources=gap['source_candidates'];limit=getattr(self,'candidate_page_size',4)
            gap['source_candidate_count']=len(sources)
            gap['source_candidates']=sources[:limit]
            gap['more_sources_via']=dict(tool='search',task_id=tid,layer='source',query=self.scopes[tasks[tid]['target']]['content'])
        packet['endpoint_evidence']=self.read(list(dict.fromkeys(ids)))
        # Build comparison routes after binding the batch's available evidence.
        packet['local_comparisons']=comparison_packet(self,tasks)
        # Exact source-field hits are navigation, never substitute person IDs.
        source_ids=list(dict.fromkeys(s for tid,g in packet['identity_connection_gaps'].items()
            if any(not self.scopes[sid]['source_refs'] for sid in [tasks[tid]['target'],*comparisons[tid]['candidate_ids']])
            for s in g['source_candidates']))
        packet['gap_source_evidence']=self.read(source_ids)
        return packet

    def prepare_wire(self,payload):
        """Completed tasks leave the next read packet; durable history stays local."""
        wire=deepcopy(payload);active=wire['tasks'];initial=wire['initial_material']
        if not isinstance(initial,dict):return wire
        comparisons={k:v for k,v in initial.get('comparison_candidates',{}).items() if k in active}
        if self is not None:
            for tid,task in active.items():
                row=comparisons.setdefault(tid,dict(target=task['target']))
                row['candidate_ids']=self.read_candidates(task)
                row['ranking_evidence']={s:v for s,v in row.get('ranking_evidence',{}).items() if s in row['candidate_ids']}
                if digest(task) in getattr(self,'candidate_page_calls',{}):
                    row.pop('next_page',None)
                    next_call=self.candidate_page_calls[digest(task)]
                    if next_call:row['next_page']=deepcopy(next_call)
        keep={t.get('target') for t in active.values()}
        keep.update(s for c in comparisons.values() for s in c.get('candidate_ids',[]))
        initial['comparison_candidates']=comparisons
        from .local_connection_interface import comparison_packet
        initial['local_comparisons']={k:v for k,v in initial.get('local_comparisons',{}).items() if k in active}
        scoped={k:v for k,v in active.items() if v.get('completion_contract')=='explicit_scope_coverage'}
        if self is not None:initial['local_comparisons'].update(comparison_packet(self,active))
        from .multi_connection_execution import progress,status_view
        initial['process_status']={tid:(progress(self,tid,t) or {}).get('state') or status_view(self,t,{})
            for tid,t in scoped.items()}
        keep.update(s for c in initial['local_comparisons'].values() for s in c['candidates'])
        initial['identity_connection_gaps']={k:v for k,v in initial.get('identity_connection_gaps',{}).items() if k in active}
        source_keep={s for g in initial['identity_connection_gaps'].values() for s in g['source_candidates']}
        initial['gap_source_evidence']=[r for r in initial.get('gap_source_evidence',[]) if r['id'] in source_keep]
        initial['endpoint_evidence']=[r for r in initial.get('endpoint_evidence',[]) if r['id'] in keep]
        if self is not None:
            # Navigation is not a read. Rehydrate only current-page objects
            # already read through this loop; the complete proof cache is local.
            keep.update(s for t in active.values() for s in getattr(self,'candidate_windows',{}).get(digest(t),[]))
            initial['endpoint_evidence']=self.read(sorted(s for s in keep if s in self.seen))
        navigation=initial.get('material_navigation',{})
        if 'nodes' in navigation:navigation['nodes']={k:v for k,v in navigation['nodes'].items() if k in keep}
        for entry in wire['history']:
            done={k:v['status'] for k,v in entry.get('decisions',{}).items() if k not in active}
            entry['decisions']={k:v for k,v in entry.get('decisions',{}).items() if k in active}
            if done:entry['completed_task_status']=done
            if 'local_feedback' in entry:entry['local_feedback']=[r for r in entry['local_feedback'] if r['task'] in active]
            if self is not None:
                retained=[]
                for result in entry.get('tool_results',[]):
                    found=set()
                    def collect(value):
                        if isinstance(value,dict):
                            if value.get('id') in self.scopes:found.add(value['id'])
                            for v in value.values():collect(v)
                        elif isinstance(value,list):
                            for v in value:collect(v)
                    collect(result.get('result',{}))
                    if found and not found<=keep:
                        entry.setdefault('local_tool_history',[]).append(dict(call=result.get('call'),stored_locally=True))
                    else:retained.append(result)
                entry['tool_results']=retained
        return wire

    def placement_index(self):
        from .material_placement import build
        fingerprint=(len(self.scopes),tuple((e['id'],e['earlier'],e['later'],e['relation']) for e in self.confirmed))
        if getattr(self,'_placement_fingerprint',None)!=fingerprint:
            self._placement_view=build(self.scopes,self.confirmed)
            self._placement_fingerprint=fingerprint
            # Cached read/follow responses contain the former constraint view.
            self.calls.clear()
        return self._placement_view

    def read(self,ids):
        rows=super().read(ids)
        placement=self.placement_index()
        for row in rows:
            material=placement['materials'].get(row['id'])
            if material:
                ids=sorted(set(material['conditions']+material['inherited_conditions']))
                row['placement_conditions']=dict(state=material['state'],parent_ids=material['parent_ids'],
                    reported_time=deepcopy(material['reported_time']),
                    constraints=[deepcopy(placement['constraints'][i]) for i in ids],
                    establishes_character_knowledge=False)
        return rows

    def card(self,sid):
        scope=self.scopes[sid];body=scope['content']
        # Technical preview, not a generated summary or a semantic cutoff.
        card=dict(id=sid,layer=scope['layer'],preview=body[:160],preview_truncated=len(body)>160,
                    content_characters=len(body),member_count=len(scope['metadata'].get('member_ids',[])),
                    next_tool='members' if scope['layer']=='scene' else 'read')
        placement=self.placement_index()['materials'].get(sid)
        if placement:
            card['placement']=dict(state=placement['state'],condition_count=len(set(placement['conditions']+placement['inherited_conditions'])),details_tool='read')
        return card

    def distinct_identity_candidates(self,rows):
        """Collapse only confirmed identity components, retaining ranked representatives.

        Candidate filtering happens first; representatives never leave task scope.
        Full members and their original evidence remain addressable via follow/read.
        """
        parent={}
        def root(x):
            parent.setdefault(x,x)
            while parent[x]!=x:
                parent[x]=parent[parent[x]];x=parent[x]
            return x
        for edge in self.confirmed:
            if edge.get('relation')=='same_entity':
                a,b=root(edge['earlier']),root(edge['later']);parent[b]=a
        seen=set();result=[]
        for row in rows:
            sid=row['id']
            component=root(sid) if sid in self.identity_endpoints else sid
            if component in seen:continue
            seen.add(component);result.append(row)
        return result

    def page(self,rows,offset):
        if type(offset) is not int or offset<0:raise ValueError('invalid cursor')
        return rows[offset:offset+8],offset+8 if offset+8<len(rows) else None

    def tool(self,call):
        result=self._tool_result(call)
        tasks=getattr(self,'run_tasks',{})
        selected={call['task_id']:tasks[call['task_id']]} if call.get('task_id') in tasks else (tasks if len(tasks)==1 else
            {tid:t for tid,t in tasks.items() if call.get('id')==t.get('target') or call.get('id') in self.read_candidates(t)})
        ids=[]
        def collect(value):
            if isinstance(value,dict):
                if value.get('id') in self.scopes:ids.append(value['id'])
                for v in value.values():collect(v)
            elif isinstance(value,list):
                for v in value:collect(v)
        collect(result)
        for task in selected.values():
            self.bind_candidates(task,ids,origin='tool:'+call['tool'])
            # A ranked/search page replaces the comparison window. Explicit
            # member/follow/read requests can add context within that page.
            if hasattr(self,'candidate_windows'):
                old=self.candidate_windows.get(digest(task),[])
                page_change=call['tool']=='search' or (call['tool']=='navigate' and 'candidate_offset' in call)
                self.candidate_windows[digest(task)]=list(dict.fromkeys(([] if page_change else old)+ids))
                if page_change:
                    if not hasattr(self,'candidate_page_calls'):self.candidate_page_calls={}
                    body=result['result'];next_call=body.get('next_page')
                    if call['tool']=='search' and body.get('next_offset') is not None:
                        next_call=dict(call,offset=body['next_offset'])
                    self.candidate_page_calls[digest(task)]=next_call
        return result

    def _tool_result(self,call):
        name=call['tool'];offset=call.get('offset',0)
        if name=='register_reference':
            from .source_endpoints import register
            return register(self,call)
        if name=='navigate':
            if 'candidate_offset' in call:
                task=getattr(self,'run_tasks',{}).get(call.get('task_id'))
                if not task or task.get('target')!=call['id']:raise ValueError('candidate page task mismatch')
                cursor=call['candidate_offset']
                if type(cursor) is not int or cursor<0:raise ValueError('candidate cursor')
                candidates=getattr(self,'candidate_queues',{}).get(digest(task),[])
                size=getattr(self,'candidate_page_size',4)
                page=candidates[cursor:cursor+size]
                return dict(reused=False,result=dict(candidates=[self.card(s) for s in page],
                    total=len(candidates),evidence_read=False,next_page=(dict(call,candidate_offset=cursor+size) if cursor+size<len(candidates) else None)))
            from .material_navigation import routes
            rows=routes(self,call['id'],call.get('layer'));page,next_offset=self.page(rows,offset)
            return dict(reused=False,result=dict(routes=page,candidates=[self.card(r['id']) for r in page],next_offset=next_offset,evidence_read=False,establishes_knowledge=False))
        if name=='search':
            q=call.get('query_id')
            if 'query' in call:
                query=call['query']
                if not isinstance(query,str) or not query.strip():raise ValueError('empty semantic query')
                task=getattr(self,'run_tasks',{}).get(call.get('task_id'),{})
                layer=call.get('layer',task.get('retrieval_layer','scene'))
                if layer not in ('scene','event','world','environment','person','reference','source'):raise ValueError('search layer')
                search_ids=self.search_ids if layer=='scene' else [i for i,x in self.scopes.items() if (x['layer']==layer or (layer=='person' and i in self.identity_endpoints)) and json.loads(i)[0] in self.search_versions]
                if task:
                    allowed=set(task.get('member_versions',candidate_versions(task)))
                    search_ids=[sid for sid in search_ids if json.loads(sid)[0] in allowed and sid!=task.get('target')]
                anchor=call.get('anchor_id')
                if anchor is not None:
                    from .material_navigation import routes
                    allowed={r['id'] for r in routes(self,anchor,layer)}
                    search_ids=[sid for sid in search_ids if sid in allowed]
                q=('dynamic-'+digest(query) if layer=='scene' else 'dynamic-'+digest([layer,query,sorted(search_ids)])) if anchor is None else 'anchored-'+digest([layer,query,anchor,sorted(search_ids)])
                if q not in self.rankings:
                    if self.semantic is None:raise ValueError('semantic backend unavailable')
                    scores=self.semantic.search(query,{i:self.scopes[i]['content'] for i in search_ids})
                    if scores.status!='complete' or set(scores.scores)!=set(search_ids):raise ValueError('incomplete retrieval')
                    self.rankings[q]=sorted([dict(id=i,score=v) for i,v in scores.scores.items()],key=lambda r:(-r['score'],r['id']))
            if q not in self.rankings:raise ValueError('unknown query')
            ranked=self.distinct_identity_candidates(self.rankings[q])
            page,next_offset=self.page(ranked,offset)
            result=dict(query_id=q,candidates=[dict(**self.card(r['id']),score=r['score']) for r in page],
                next_offset=next_offset,total=len(ranked),raw_total=len(self.rankings[q]),evidence_read=False)
            if 'query' in call and task and layer in ('person','reference','source'):
                # This page is the retrieval unit, not the whole confirmed chain.
                result['material']=self.read([r['id'] for r in page])
                result['evidence_read']=True
                names=self.scopes[task['target']]['metadata'].get('names',[])
                matched=any(set(names).intersection(self.scopes[r['id']]['metadata'].get('names',[])) for r in page)
                if layer!='source' and names and not matched:
                    # Exact field miss is a retrieval fallback, not an identity decision.
                    originals=[sid for sid,scope in self.scopes.items() if scope['layer']=='source' and json.loads(sid)[0] in allowed
                        and any(name in scope['content'] for name in names)]
                    if originals:
                        fq='source-fallback:'+digest([query,originals])
                        if fq not in self.rankings:
                            scores=self.semantic.search(query,{sid:self.scopes[sid]['content'] for sid in originals})
                            if scores.status!='complete' or set(scores.scores)!=set(originals):raise ValueError('incomplete source fallback')
                            self.rankings[fq]=sorted([dict(id=sid,score=score) for sid,score in scores.scores.items()],key=lambda r:(-r['score'],r['id']))
                        original_page,cursor=self.page(self.rankings[fq],offset)
                        result['source_fallback']=dict(query_id=fq,material=self.read([r['id'] for r in original_page]),
                            next_offset=cursor,total=len(originals),authority='literal_source_candidates_not_identity')
            return dict(reused=False,result=result)
        if name in ('members','expand','read'):
            sid=call['id'];scope=self.scopes[sid]
            if scope['layer']=='scene':
                version=json.loads(sid)[0]
                ids=[key(version,'event',n) for n in scope['metadata']['member_ids']]
                if call.get('query'):
                    query=call['query']
                    if not isinstance(query,str) or not query.strip():raise ValueError('empty member query')
                    rank_key='members:'+digest([sid,query])
                    if rank_key not in self.rankings:
                        if self.semantic is None:raise ValueError('semantic backend unavailable')
                        scores=self.semantic.search(query,{i:self.scopes[i]['content'] for i in ids})
                        if scores.status!='complete' or set(scores.scores)!=set(ids):raise ValueError('incomplete member retrieval')
                        self.rankings[rank_key]=sorted([dict(id=i,score=v) for i,v in scores.scores.items()],key=lambda r:(-r['score'],r['id']))
                    ids=[r['id'] for r in self.rankings[rank_key]]
                page,next_offset=self.page(ids,offset)
                if name!='expand':
                    return dict(reused=False,result=dict(id=sid,members=[self.card(i) for i in page],next_offset=next_offset,total=len(ids),order='retrieval_priority' if call.get('query') else 'stored_order',evidence_read=False))
                return dict(reused=False,result=dict(id=sid,material=self.read(page),next_offset=next_offset,total=len(ids),order='stored_order_not_new_time_claim'))
            if name!='read':raise ValueError('requires Scene')
            return dict(reused=False,result=dict(material=self.read([sid]),order='explicit_object'))
        if name=='follow':
            sid=call['id']
            if sid not in self.scopes:raise ValueError('unknown source')
            edges=[e for e in self.confirmed if sid in (e['earlier'],e['later'])]
            page,next_offset=self.page(edges,offset);self.followed.update(e['id'] for e in page)
            ids=list(dict.fromkeys(i for e in page for i in (e['earlier'],e['later'])))
            gaps={tid:self.identity_gap(t) for tid,t in getattr(self,'run_tasks',{}).items()
                if t.get('kind')=='identity' and (t['target']==sid or any(sid in (e['earlier'],e['later']) and t['target'] in (e['earlier'],e['later']) for e in edges))}
            return dict(reused=False,result=dict(edges=[{k:v for k,v in e.items() if k!='evidence'} for e in page],
                candidates=[self.card(i) for i in ids],next_offset=next_offset,total=len(edges),evidence_read=False,
                identity_connection_gaps=gaps))
        return super().tool(call)

    def pending(self,tasks):
        from collections import deque
        from .multi_connection_execution import progress
        for tid,task in tasks.items():
            if (task.get('completion_contract')=='explicit_scope_coverage' and tid in self.reused
                    and not self.reused[tid].get('decision',{}).get('multi_connection')):
                del self.reused[tid]
            p=progress(self,tid,task)
            if p and p['complete']:
                self.reused[tid]=dict(id='gap-complete:'+digest([tid,p]),task=deepcopy(task),
                    decision=dict(status='connected',multi_connection=True,receipt_ids=p['receipt_ids']))
            elif tid in self.reused and self.reused[tid].get('decision',{}).get('multi_connection'):
                del self.reused[tid]
        graph={}
        for edge in self.confirmed:
            if edge.get('relation')!='same_entity':continue
            a,b=edge['earlier'],edge['later']
            graph.setdefault(a,[]).append((b,edge['id']))
            graph.setdefault(b,[]).append((a,edge['id']))
        for tid,task in tasks.items():
            if tid in self.reused and self.reused[tid]['task']==task:continue
            if task.get('kind')!='identity' or 'same_entity' not in task.get('allowed_relations',[]):continue
            target=task.get('target');queue=deque([(target,[])]);seen={target};found=None
            while queue:
                node,path=queue.popleft()
                if path and node in self.identity_endpoints and json.loads(node)[0] in candidate_versions(task):
                    found=(node,path);break
                for other,eid in graph.get(node,[]):
                    if other not in seen:seen.add(other);queue.append((other,path+[eid]))
            if found:
                node,path=found
                evidence=[dict(id=sid,**deepcopy(ref)) for sid in (node,target) for ref in self.scopes[sid]['source_refs']]
                if not {node,target}<={e['id'] for e in evidence}:continue
                decision=dict(status='connected',from_id=node,to_id=target,relation='same_entity',
                    reason='reuse confirmed same_entity path',evidence=evidence,reused_edges=path)
                receipt=dict(id='chain-reuse:'+digest([task,path]),task=deepcopy(task),decision=decision,
                    authority='confirmed_identity_chain_reuse_no_new_semantic_judgment')
                self.reused[tid]=receipt
                with self.index.db:self.index.db.execute('INSERT OR IGNORE INTO scene_decisions VALUES (?,?,?)',
                    (receipt['id'],tid,json.dumps(receipt,ensure_ascii=False,sort_keys=True)))
        return {k:v for k,v in tasks.items() if k not in self.reused or self.reused[k]['task']!=v}


    def accept(self,data,tasks,*,final=False):
        data=deepcopy(data)
        for tid,d in data.get('decisions',{}).items():
            if d.get('status')!='connected':continue
            if tasks[tid].get('completion_contract')=='explicit_scope_coverage' and not tasks[tid].get('parent_gap'):
                raise ValueError('process gap requires coverage-aware submission')
            if d.get('relation')=='group_members':
                members=d.get('member_ids',[])
                if not members or len(members)!=len(set(members)):raise ValueError('explicit unique group members required')
                if d.get('from_id') not in members:raise ValueError('group from_id must be one member')
            original_ids={f:d[f] for f in ('from_id','to_id')}
            for field,value in original_ids.items():
                if value not in self.scopes:
                    matches=[sid for sid in self.scopes if json.loads(sid)[2]==value or self._same_key(sid,value)]
                    if len(matches)!=1:raise ValueError('ambiguous endpoint alias')
                    d[field]=matches[0]
            d.setdefault('returned_endpoint_ids',original_ids)
            # Recover an explicit named mention selected by the model from a
            # source endpoint. This binds its proposal, never asserts identity
            # from a source hit alone. Ambiguous/missing mentions stay pending.
            source=d['from_id'];target=d['to_id']
            if (d.get('relation')=='same_entity' and self.scopes[source]['layer']=='source'
                    and target in self.identity_endpoints and target==tasks[tid]['target']):
                names=list(dict.fromkeys(self.scopes[target]['metadata'].get('names',[])))
                proofs=[p for p in d.get('evidence_ids',[]) if p in self.proofs and self.proofs[p]['id']==source]
                if (len(names)==1 and names[0] in d.get('reason','') and proofs
                        and self.scopes[source]['content'].count(names[0])==1
                        and any(names[0] in self.proofs[p]['quote'] for p in proofs)):
                    from .source_endpoints import register
                    prior=getattr(self,'run_tasks',None);self.run_tasks={**(prior or {}),tid:tasks[tid]}
                    try:bound=register(self,dict(task_id=tid,surface=names[0],evidence_ids=proofs))['result']
                    finally:
                        if prior is None:del self.run_tasks
                        else:self.run_tasks=prior
                    d['from_id']=bound['endpoint']
                    d['evidence_ids']+= [p['proof_id'] for m in bound['material'] for p in m['sources']]
                    d['source_endpoint_binding']=dict(source=source,surface=names[0],method='unique_literal_named_in_model_proposal')
            # A Scene proof already contains exact member evidence. Bind that same
            # evidence locally, never invent or broaden a character projection.
            original_proofs=[self.proofs[p] for p in d.get('evidence_ids',[]) if p in self.proofs]
            d.setdefault('returned_evidence_ids',list(d.get('evidence_ids',[])))
            for sid in (d['from_id'],d['to_id']):
                matching=[]
                for proof in original_proofs:
                    if proof['id']==sid:continue
                    parent=self.scopes[proof['id']]
                    version,layer,local=json.loads(sid)
                    if json.loads(proof['id'])[0]!=version:continue
                    forward=parent['layer']=='scene' and layer=='event' and local in parent['metadata']['member_ids']
                    reverse=parent['layer']=='event' and layer=='scene' and json.loads(proof['id'])[2] in self.scopes[sid]['metadata']['member_ids']
                    shared_identity_source=(sid in self.identity_endpoints and sid in self.seen)
                    if not (forward or reverse or shared_identity_source):continue
                    same={k:v for k,v in proof.items() if k not in ('id','source_index')}
                    if same in self.scopes[sid]['source_refs']:matching.append(same)
                if matching:
                    rows=self.read([sid])
                    for ref in rows[0]['sources']:
                        if {k:v for k,v in ref.items() if k!='proof_id'} in matching:
                            d['evidence_ids'].append(ref['proof_id'])
            d['evidence_ids']=list(dict.fromkeys(d['evidence_ids']))
            invalid=[p for p in d['evidence_ids'] if p not in self.proofs]
            if invalid:
                valid=[p for p in d['evidence_ids'] if p in self.proofs]
                # Drop only unbound extra citations after BOTH chosen endpoints
                # retain model-selected, exactly bound original evidence.
                if {d['from_id'],d['to_id']} <= {self.proofs[p]['id'] for p in valid}:
                    d['unbound_evidence_ids']=list(dict.fromkeys(d.get('unbound_evidence_ids',[])+invalid))
                    d['evidence_ids']=valid
                    d['evidence_binding_note']='invalid_extra_handles_retained_for_review_not_used_as_evidence'

        out=super().accept(data,tasks,final=final)
        for tid,d in out['decisions'].items():
            if d['status']!='connected':continue
            a=d['from_id'];b=d['to_id']
            if a==b or a not in self.seen or b not in self.seen:raise ValueError('unread connection endpoint')
            if b!=tasks[tid]['target']:raise ValueError('wrong task target')
            if tasks[tid].get('kind')=='identity':
                if a not in self.identity_endpoints or b not in self.identity_endpoints:raise ValueError('identity requires person or local-reference endpoints')
                if json.loads(a)[0] not in (tasks[tid].get('member_versions',candidate_versions(tasks[tid])) if d['relation']=='group_members' else candidate_versions(tasks[tid])):raise ValueError('identity predecessor outside task scope')
            if d['relation'] not in tasks[tid]['allowed_relations']:raise ValueError('relation outside task')
            if not {a,b}<={p['id'] for p in d['evidence']}:raise ValueError('both endpoint proofs required')
            if d['relation']=='group_members':
                for member in d['member_ids']:
                    if member==b or member not in self.identity_endpoints or member not in self.seen:raise ValueError('unread or invalid group member')
                    if json.loads(member)[0] not in tasks[tid].get('member_versions',candidate_versions(tasks[tid])):raise ValueError('group member outside task scope')
                    if member not in {p['id'] for p in d['evidence']}:raise ValueError('group member proof required')
            if d['relation']=='after':
                # Prevent a temporal cycle; recall edges are not temporal edges.
                todo=[b];seen=set()
                while todo:
                    n=todo.pop()
                    if n==a:raise ValueError('temporal cycle')
                    if n in seen:continue
                    seen.add(n);todo.extend(e['later'] for e in self.confirmed if e['earlier']==n and e['relation']=='after')
        return out

    @staticmethod
    def _same_key(a,b):
        try:return json.loads(a)==json.loads(b)
        except (ValueError,TypeError):return False

    def accept_individually(self,data,tasks,*,final=False):
        from .bound_evidence_loop import normalize_envelope
        data=deepcopy(normalize_envelope(data))
        known=getattr(self,'run_tasks',tasks)
        if isinstance(data.get('decisions'),dict):
            normalized={}
            for tid,d in data['decisions'].items():
                for field in ('from_id','to_id'):
                    if field in d and d[field] not in self.scopes:
                        matches=[sid for sid in self.scopes if self._same_key(sid,d[field])]
                        if len(matches)==1:d[field]=matches[0]
                if tid not in known and tid.startswith('identity:'):
                    matches=[k for k in known if k.startswith('identity:') and self._same_key(k[9:],tid[9:])]
                    if len(matches)==1:tid=matches[0]
                if tid not in tasks and tid in getattr(self,'accepted_in_run',{}):
                    old=self.accepted_in_run[tid]
                    fields=('status','from_id','to_id','relation','reason','evidence_ids','reused_edges')
                    if all(d.get(k,[])==(old.get('returned_evidence_ids',old.get(k,[])) if k=='evidence_ids' else old.get(k,[])) for k in fields):continue
                    if not hasattr(self,'quarantined'):self.quarantined=[]
                    self.quarantined.append(dict(task=tid,decision=deepcopy(d),reason='changed resubmission of completed task',status='retained_prior_decision_not_overwritten'))
                    continue
                if tid in normalized:raise ValueError('duplicate task after normalization')
                normalized[tid]=d
            data['decisions']=normalized

        if data.get('calls') or set(data)!={'calls','decisions'}:
            return self.accept(data,tasks,final=final)
        if not isinstance(data['decisions'],dict) or not set(data['decisions'])<=set(tasks):
            raise ValueError('unknown task or response shape')
        accepted={}
        if not hasattr(self,'quarantined'):self.quarantined=[]
        for tid,decision in data['decisions'].items():
            try:
                decision=normalize_identity_endpoints(decision,tasks[tid])
                if (tasks[tid].get('completion_contract')=='explicit_scope_coverage'
                        and decision.get('status')=='connected' and 'connections' not in decision):
                    decision=dict(connections=[deepcopy(decision)],coverage='unspecified',
                        legacy_single_edge=True)
                if 'connections' in decision:
                    from .multi_connection_execution import execute
                    accepted[tid]=execute(self,tid,tasks[tid],decision)
                    continue
                checked=self.accept(dict(calls=[],decisions={tid:decision}),{tid:tasks[tid]},final=final)
                if decision['status']=='rejected':
                    a=decision.get('from_id');b=decision.get('to_id')
                    if a not in self.scopes or b!=tasks[tid]['target']:raise ValueError('candidate rejection requires explicit pair')
                    if not {a,b}<={p['id'] for p in checked['decisions'][tid]['evidence']}:raise ValueError('both endpoint proofs required')
                    checked['decisions'][tid]['local_disposition']='candidate_rejected_task_open'
                accepted.update(checked['decisions'])
                if not hasattr(self,'accepted_in_run'):self.accepted_in_run={}
                self.accepted_in_run.update(deepcopy({k:v for k,v in checked['decisions'].items() if not v.get('local_disposition')}))
            except (ValueError,KeyError,TypeError) as exc:
                self.quarantined.append(dict(task=tid,decision=deepcopy(decision),reason=str(exc),status='local_binding_pending_not_semantic_rejection'))
        return dict(calls=[],decisions=accepted)

    def feedback(self,active):
        latest={q['task']:q for q in getattr(self,'quarantined',[]) if q['task'] in active}
        result=[]
        from .multi_connection_execution import progress
        for tid,task in active.items():
            p=progress(self,tid,task)
            if p:result.append(dict(task=tid,disposition='partial_connections_gap_open',
                accepted_receipts=p['receipt_ids'],remaining=p['remaining'],outcomes=p['outcomes'],
                invalid_receipts=p['invalid_receipts'],state=p['state']))
        for tid,q in latest.items():
            d=q['decision'];task=active[tid]
            row=dict(task=tid,disposition='not_completed',reason=q['reason'],target=task.get('target'),prior_versions=task.get('prior_versions',[]),returned_endpoints={k:d.get(k) for k in ('from_id','to_id')})
            valid=[self.proofs[p] for p in d.get('evidence_ids',[]) if p in self.proofs]
            covered={p['id'] for p in valid}
            row['endpoints_missing_selected_proof']=[d[k] for k in ('from_id','to_id') if d.get(k) in self.scopes and d[k] not in covered]
            row['available_endpoint_proof_ids']={sid:[p for p,v in self.proofs.items() if v['id']==sid] for sid in row['endpoints_missing_selected_proof']}
            row['unbound_evidence_ids']=[p for p in d.get('evidence_ids',[]) if p not in self.proofs]
            row['unretrieved_edges']=[e for e in d.get('reused_edges',[]) if e not in self.followed]
            row['next_tools']=[dict(tool='read',id=sid) for sid in row['endpoints_missing_selected_proof'] if not row['available_endpoint_proof_ids'][sid]]
            if q['reason']=='identity predecessor outside task scope':
                row['required_resolution']='select an evidence-supported endpoint in prior_versions; same-chapter proposal remains separate and uncommitted'
            elif q['reason']=='wrong task target':row['required_resolution']='bind the decision to the supplied target; do not overwrite another task'
            else:row['required_resolution']='select supporting evidence or return a genuine unresolved decision'
            result.append(row)
        return result

    def commit(self,tasks,decisions):
        # Revalidate while proof handles and task scope are still available.
        from .receipt_validity import active,stored
        multi_ids={rid for d in decisions.values() if d.get('multi_connection') for rid in d.get('receipt_ids',[])}
        multi_receipts=[r for r in active(self.index,stored(self.index)) if r['id'] in multi_ids]
        decisions={tid:d for tid,d in decisions.items() if not d.get('multi_connection')}
        checked=self.accept(dict(calls=[],decisions=decisions),tasks,final=True)['decisions'];receipts=[]
        with self.index.db:
            for tid,d in checked.items():
                rid='scene-link:'+digest([tid,tasks[tid],d])
                receipt=dict(id=rid,task=deepcopy(tasks[tid]),decision=d,character_memory_updated=False,
                    authority='model_connection_receipt_not_independent_semantic_audit')
                self.index.db.execute('INSERT OR IGNORE INTO scene_decisions VALUES (?,?,?)',(rid,tid,json.dumps(receipt,ensure_ascii=False)))
                receipts.append(receipt)
        for tid,d in checked.items():
            if d['status']!='connected':continue
            receipt=next(r for r in receipts if r['task']==tasks[tid] and r['decision']==d)
            self.reused[tid]=receipt
            if not any(e['id']==receipt['id'] for e in self.confirmed):
                self.confirmed.append(dict(id=receipt['id'],earlier=d['from_id'],later=d['to_id'],relation=d['relation'],authority='model_connected_source_bound',evidence=d['evidence']))
        return receipts+multi_receipts


def _run_scene_batch(loop,tasks,initial,invoke,*,max_calls=3,checkpoint=None):
    """Production orchestration: reuse settled task receipts before any API call."""
    from .bound_evidence_loop import run_bound_loop
    pending=loop.pending(tasks)
    reused={tid:loop.reused[tid] for tid in tasks if tid not in pending}
    if not pending:
        return dict(status='reused',pending=[],metrics=[],history=[],decisions={},receipts=[],reused=reused,character_memory_updated=False)
    loop.run_tasks=deepcopy(pending)
    if getattr(loop,'retrieval_policy',None)=='typed_multiroute_v1' and loop.semantic is not None:
        from .typed_retrieval import prepare
        if not hasattr(loop,'retrieval_receipts'):loop.retrieval_receipts={}
        for tid,task in pending.items():
            if (task.get('kind')!='identity' and loop.scopes[task['target']]['layer'] in ('scene','event','environment','world')
                    and digest(task) not in getattr(loop,'candidate_routes',{})):
                loop.retrieval_receipts[tid]=prepare(loop,task)
    initial=loop.prepare_initial(pending,initial)
    from .candidate_pass import cached,save
    assessed=cached(loop,pending)
    # Previously examined pages are skipped locally; they spend no new calls.
    from .candidate_pass import advance_pages
    while assessed and advance_pages(loop,pending,assessed):
        initial=loop.prepare_initial(pending,initial)
        assessed=cached(loop,pending)
    if assessed:
        original=pending
        pending={tid:t for tid,t in pending.items() if tid not in assessed}
        if not pending:
            return dict(status='pending',stop_reason='candidate_page_reused',pending=list(original),metrics=[],history=[],
                decisions={},receipts=[],reused=reused,page_assessments=assessed,local_binding_pending=[],character_memory_updated=False)
        loop.run_tasks=deepcopy(pending)
        initial=loop.prepare_initial(pending,initial)
    def transport(payload,validate,turn):
        from .local_connection_interface import LocalHandles,bind_source_catalog_evidence
        wire=compact_payload(payload,share_sources=True)
        identifiers=set(loop.scopes)|set(loop.proofs)|set(payload['tasks'])|set(loop.rankings)
        identifiers.update(json.loads(s)[2] for s in loop.scopes)
        identifiers.update(e['id'] for e in loop.confirmed)
        identifiers.update(wire['source_catalog'])
        identifiers.update(wire['read_materials'])
        handles=LocalHandles(wire,identifiers);handles.persist(loop.index)
        encoded=handles.encode(wire)
        from .request_budget import inspect_packet,RequestBudgetExceeded
        receipt=inspect_packet(encoded,getattr(loop,'max_request_characters',60000))
        receipt.update(request_id=handles.request_id,tasks=list(payload['tasks']),turn=turn)
        with loop.index.db:
            loop.index.db.execute('CREATE TABLE IF NOT EXISTS request_assembly_receipts (id TEXT PRIMARY KEY,payload TEXT)')
            loop.index.db.execute('INSERT OR REPLACE INTO request_assembly_receipts VALUES (?,?)',
                (handles.request_id,json.dumps(receipt,ensure_ascii=False)))
        if receipt['status']!='ready':raise RequestBudgetExceeded(receipt)
        return invoke(encoded,lambda data:loop.accept_individually(bind_source_catalog_evidence(handles.decode(data),wire),payload['tasks'],final=payload['phase']=='finalize'),turn)
    result=run_bound_loop(loop,pending,initial,transport,max_calls=max_calls,reserve_finalization=False,checkpoint=checkpoint)
    result['local_binding_pending']=deepcopy(getattr(loop,'quarantined',[]))
    result['receipts']=loop.commit(pending,result['decisions'])
    save(loop,pending,result.get('page_assessments',{}))
    result['page_assessments']={**assessed,**result.get('page_assessments',{})}
    if assessed:
        result['pending']=list(dict.fromkeys([*result['pending'],*assessed]))
        result['status']='pending'
    from .multi_connection_execution import progress
    from .receipt_validity import active,stored
    edge_ids={rid for tid,t in pending.items() for rid in (progress(loop,tid,t) or {}).get('receipt_ids',[])}
    result['receipts']=list({r['id']:r for r in result['receipts']+[r for r in active(loop.index,stored(loop.index)) if r['id'] in edge_ids]}.values())
    result['reused']=reused
    return result


def run_scene_loop(loop,tasks,initial,invoke,*,max_calls=3,checkpoints=None):
    from .process_workflow import partition,stage_packet,STAGES,process_components,local_batches
    from collections import deque
    if max_calls<1:raise ValueError('positive call budget required')
    pending=loop.pending(tasks)
    reused={tid:loop.reused[tid] for tid in tasks if tid not in pending}
    if not pending:return dict(status='reused',pending=[],metrics=[],history=[],decisions={},receipts=[],reused=reused,character_memory_updated=False)
    stages=partition(loop,pending);decisions={};metrics=[];history=[];receipts=[];stage_receipts=[];deferred=[];assessments={}
    checkpoints=deepcopy(checkpoints or {})
    # Small task pages share source catalogs; oversized pages split before API.
    batches=deque((name,page) for name in STAGES for page in local_batches(stages[name],getattr(loop,'max_tasks_per_request',4)))
    while batches:
        name,selected=batches.popleft()
        queued=selected
        selected=loop.pending(queued)
        reused.update({tid:loop.reused[tid] for tid in queued if tid not in selected})
        checkpoint_key=name+':'+digest(list(selected))
        if not selected:continue
        remaining=max_calls-len(metrics)
        if remaining<1:
            deferred.extend(selected);stage_receipts.append(dict(stage=name,tasks=list(selected),status='deferred_budget'));continue
        offset=len(metrics)
        packet=stage_packet(loop,name,selected,initial)
        # Priority is ordering, not an arbitrary two-call investigation cap.
        # Search/read/follow may use the remaining shared budget; later stages
        # stay deferred rather than forcing a decision without read evidence.
        options=dict(max_calls=remaining)
        if checkpoint_key in checkpoints:
            loop.restore_checkpoint(checkpoints[checkpoint_key],selected)
            packet=stage_packet(loop,name,selected,initial)
            options['checkpoint']=checkpoints[checkpoint_key]
        result=_run_scene_batch(loop,selected,packet,lambda p,v,n:invoke(p,v,offset+n),**options)
        if result.get('stop_reason')=='input_budget' and not result['metrics'] and len(selected)>1:
            halves=local_batches(selected,(len(selected)+1)//2)
            batches.extendleft((name,part) for part in reversed(halves))
            stage_receipts.append(dict(stage=name,tasks=list(selected),status='split_before_api',calls=0,
                input_budget_receipts=result.get('input_budget_receipts',[])))
            continue
        if 'checkpoint' in result:checkpoints[checkpoint_key]=result['checkpoint']
        reused.update(result.get('reused',{}))
        assessments.update(result.get('page_assessments',{}))
        decisions.update(result['decisions']);metrics.extend(result['metrics']);history.extend(result['history']);receipts.extend(result['receipts'])
        stage_receipts.append(dict(stage=name,tasks=list(selected),status=result['status'],calls=len(result['metrics']),
            stop_reason=result.get('stop_reason'),input_budget_receipts=result.get('input_budget_receipts',[])))
        for receipt in result['receipts']:
            d=receipt['decision']
            if d['status']=='connected':
                parent=next((t for t in selected if selected[t]==receipt['task']),None)
                if parent is not None:loop.reused[parent]=receipt
                if not any(e['id']==receipt['id'] for e in loop.confirmed):
                    loop.confirmed.append(dict(id=receipt['id'],earlier=d['from_id'],later=d['to_id'],relation=d['relation'],authority='model_connected_source_bound',evidence=d['evidence']))
    unresolved=[tid for tid in pending if tid not in decisions and tid not in reused]
    from .multi_connection_execution import progress,status_view
    task_states={tid:(progress(loop,tid,t) or {}).get('state') or status_view(loop,t,{})
        for tid,t in tasks.items() if t.get('completion_contract')=='explicit_scope_coverage'}
    return dict(status='completed' if not unresolved else 'pending',pending=unresolved,deferred=deferred,metrics=metrics,history=history,decisions=decisions,receipts=receipts,reused=reused,
        checkpoints=checkpoints,stages=stage_receipts,page_assessments=assessments,task_states=task_states,process_components=process_components(loop),local_binding_pending=deepcopy(getattr(loop,'quarantined',[])),character_memory_updated=False)


def compact_payload(payload,*,share_sources=False):
    """A per-request evidence catalog; never silently remove source or role content."""
    catalog={}
    def visit(value):
        if isinstance(value,list):return [visit(x) for x in value]
        if not isinstance(value,dict):return value
        if 'sources' in value and 'id' in value and 'content' in value:
            material={k:deepcopy(v) for k,v in value.items() if k!='metadata'}
            context={k:deepcopy(v) for k,v in value.get('metadata',{}).items() if k in ('owners','objects','acquisitions','time_context','temporal_notes','auxiliary','status','placement','grouping_basis','relation_to_previous','previous','content_scope','view_subject')}
            from .role_retrieval import reading_context
            context.update(reading_context(value.get('metadata',{})))
            if context:material['context']=context
            # Internal metadata stays local. Source, content and type remain readable.
            ref='read:'+digest(material)
            catalog[ref]=material
            return dict(material_ref=ref,id=value['id'])
        return {k:visit(v) for k,v in value.items()}
    result=visit(payload);result['read_materials']=catalog
    if share_sources:
        sources={}
        for material in catalog.values():
            bound=[]
            for source in material.get('sources',[]):
                raw={k:deepcopy(v) for k,v in source.items() if k!='proof_id'}
                ref='source:'+digest(raw)
                sources[ref]=raw
                bound.append(dict(proof_id=source['proof_id'],source_ref=ref))
            material['sources']=bound
        result['source_catalog']=sources
    return result
