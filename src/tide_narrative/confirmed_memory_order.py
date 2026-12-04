"""Read-only partial process order; unrelated items never gain a time edge."""
import json

def order_view(characters,scopes,edges):
    stage_memberships={}
    for sid,node in scopes.items():
        if node.get('layer')!='scene':continue
        version=json.loads(sid)[0]
        for item in node['metadata']['member_ids']:
            event=json.dumps([version,'event',item],ensure_ascii=False)
            stage_memberships.setdefault(event,set()).add(sid)
    def raw_members(sid):
        node=scopes.get(sid,{})
        if node.get('layer')=='event':return {sid}
        if node.get('layer')=='scene':
            version=json.loads(sid)[0]
            return {json.dumps([version,'event',x],ensure_ascii=False) for x in node['metadata']['member_ids']}
        return set()
    def members(sid):
        node=scopes.get(sid,{})
        if node.get('layer')=='event':return {sid}
        if node.get('layer')=='scene':
            # Being present at an early phase does not put a whole multi-phase
            # account before everything in the next phase. Keep that scope
            # condition for later placement, not a strict whole-memory edge.
            return {event for event in raw_members(sid) if len(stage_memberships[event])==1}
        return set()
    temporal=[e for e in edges if e['relation'] in ('after','continues')]
    global_graph={}
    for edge in temporal:
        for a in sorted(members(edge['earlier'])):
            for b in sorted(members(edge['later'])):
                if a!=b:global_graph.setdefault(a,[]).append((b,edge))
    result={}
    for c in characters:
        memories=[m for ep in c['episodes'] for m in ep['memories']]
        ids=[m['id'] for m in memories];by_event={}
        for m in memories:by_event.setdefault(m['event'],[]).append(m['id'])
        graph={x:set() for x in ids};indegree={x:0 for x in ids};constraints=[];unprojected=[]
        for edge in temporal:
            excluded=(raw_members(edge['earlier'])-members(edge['earlier']))|(raw_members(edge['later'])-members(edge['later']))
            affected=[x for ev in sorted(excluded) for x in by_event.get(ev,[])]
            if affected:
                unprojected.append(dict(receipt_id=edge['id'],relation=edge['relation'],
                    earlier=edge['earlier'],later=edge['later'],affected_memory_ids=affected,
                    reason='multi_phase_member_interval_not_whole_before',source_constraint_preserved=True))
            a=[x for ev in sorted(members(edge['earlier'])) for x in by_event.get(ev,[])]
            b=[x for ev in sorted(members(edge['later'])) for x in by_event.get(ev,[])]
            if not a or not b:continue
            constraints.append(dict(receipt_id=edge['id'],relation=edge['relation'],from_memory_ids=a,to_memory_ids=b))
            for x in a:
                for y in b:
                    if x!=y and y not in graph[x]:graph[x].add(y);indegree[y]+=1
        # Keep confirmed paths through events this character did not acquire.
        for start,source_ids in by_event.items():
            queue=[(start,[])];seen={start}
            for node,path in queue:
                for dest,edge in global_graph.get(node,[]):
                    if dest==start:
                        # A cycle through an unacquired event remains a
                        # conflict; filtering personal content cannot erase it.
                        cycle=path+[edge]
                        constraints.append(dict(receipt_ids=[e['id'] for e in cycle],
                            relation='confirmed_process_cycle',path_relations=[e['relation'] for e in cycle],
                            from_memory_ids=source_ids,to_memory_ids=source_ids))
                        for x in source_ids:
                            if x not in graph[x]:graph[x].add(x);indegree[x]+=1
                        continue
                    if dest in seen:continue
                    seen.add(dest)
                    newpath=path+[edge]
                    if dest in by_event and len(newpath)>1:
                        constraints.append(dict(receipt_ids=[e['id'] for e in newpath],
                            relation='confirmed_process_path',path_relations=[e['relation'] for e in newpath],
                            from_memory_ids=source_ids,to_memory_ids=by_event[dest]))
                        for x in source_ids:
                            for y in by_event[dest]:
                                if x!=y and y not in graph[x]:graph[x].add(y);indegree[y]+=1
                    queue.append((dest,newpath))
        remaining=set(ids);batches=[]
        while remaining:
            ready=[x for x in ids if x in remaining and indegree[x]==0]
            if not ready:break
            batches.append(ready);remaining.difference_update(ready)
            for x in ready:
                for y in graph[x]:indegree[y]-=1
        result[c['id']]=dict(batches=batches,constraints=constraints,unprojected_constraints=unprojected,
            ordered_memory_ids=[x for batch in batches for x in batch],
            blocked_memory_ids=[x for x in ids if x in remaining],
            status='constraint_conflict' if remaining else 'ready',
            semantics='partial_process_order; after=strict precedence; continues=process continuation; batch membership and batch rank do not establish pairwise time; source order only breaks display ties')
    return result
