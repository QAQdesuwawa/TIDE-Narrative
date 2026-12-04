"""Local comparison packets and request-scoped handles; no semantic inference."""
import json
import re
from copy import deepcopy
from .pipeline import digest


def bind_source_catalog_evidence(data,packet):
    """Resolve an explicitly cited shared source to its sent endpoint proofs.

    This is a request-local alias, not a search or a semantic evidence guess.
    Other materials sharing the quote never acquire a proof through this route.
    """
    result=deepcopy(data)
    catalog=packet.get('source_catalog',{})
    bindings={}
    for material in packet.get('read_materials',{}).values():
        for source in material.get('sources',[]):
            ref=source.get('source_ref')
            if ref in catalog:
                bindings.setdefault((material['id'],ref),[]).append(source['proof_id'])
    for decision in result.get('decisions',{}).values():
        for edge in decision.get('connections',[decision]):
            if not isinstance(edge,dict) or not isinstance(edge.get('evidence_ids'),list):continue
            original=edge['evidence_ids'];resolved=[]
            for ref in original:
                matches=list(dict.fromkeys(p for endpoint in (edge.get('from_id'),edge.get('to_id'))
                    for p in bindings.get((endpoint,ref),[])))
                resolved.extend(matches or [ref])
            resolved=list(dict.fromkeys(resolved))
            if resolved!=original:
                edge.setdefault('returned_evidence_ids',deepcopy(original))
                edge['evidence_ids']=resolved
                edge['source_catalog_binding']='exact_sent_source_for_explicit_endpoints'
    return result


def comparison_packet(loop,tasks):
    packets={}
    for tid,t in tasks.items():
        target=t['target'];previous=t.get('previous_navigation')
        # Previous is a navigation route. Once a ranked window exists it does
        # not re-enter every later page as an extra comparison candidate.
        fallback=[previous] if previous in loop.scopes and digest(t) not in getattr(loop,'candidate_windows',{}) else []
        candidates=list(dict.fromkeys(fallback+loop.read_candidates(t)))
        materials=list(dict.fromkeys([target,*candidates]))
        # Child bodies/cards are available through members/expand, not eagerly
        # duplicated in every comparison. IDs remain locally selectable.
        children={s:[json.dumps([json.loads(s)[0],'event',m],ensure_ascii=False)
                     for m in loop.scopes[s]['metadata'].get('member_ids',[])] for s in materials
                     if loop.scopes[s]['metadata'].get('member_ids')}
        packets[tid]=dict(target=target,candidates=candidates,task_scope=deepcopy(t.get('task_scope',{})),
            navigation=dict(previous=previous,establishes_order=False),
            selectable_children=children,
            child_cards={},
            child_navigation={s:dict(tool='members',id=s) for s in children},
            confirmed_constraints=[deepcopy(e) for e in loop.confirmed
                if e['earlier'] in materials and e['later'] in materials],
            scope='model_selected_existing_material_or_child',completion='not_inferred_from_single_edge')
    return packets


class LocalHandles:
    def __init__(self,payload,identifiers):
        self.request_id=digest(payload)
        self.forward={s:'H'+self.request_id[:12]+'_'+str(n+1) for n,s in enumerate(sorted(set(identifiers)))}
        self.reverse={v:k for k,v in self.forward.items()}

    def convert(self,value,mapping):
        if isinstance(value,str):return mapping.get(value,value)
        if isinstance(value,list):return [self.convert(x,mapping) for x in value]
        if isinstance(value,dict):return {mapping.get(k,k):self.convert(v,mapping) for k,v in value.items()}
        return value

    def encode(self,value):return self.convert(value,self.forward)
    def decode(self,value):
        def check(x):
            if isinstance(x,str) and re.fullmatch(r'H[0-9a-f]{12}_\d+',x) and x not in self.reverse:
                raise ValueError('handle from another request')
            if isinstance(x,dict):
                for k,v in x.items():check(k);check(v)
            if isinstance(x,list):
                for v in x:check(v)
        check(value)
        return self.convert(value,self.reverse)

    def persist(self,index):
        with index.db:
            index.db.execute('CREATE TABLE IF NOT EXISTS local_handle_receipts (id TEXT PRIMARY KEY,payload TEXT)')
            index.db.execute('INSERT OR IGNORE INTO local_handle_receipts VALUES (?,?)',
                (self.request_id,json.dumps(self.reverse,ensure_ascii=False,sort_keys=True)))


def reduce_connections(data,handles,packets):
    """Decode proposed multi-edges, retaining partial/unspecified gap coverage.

    Returns a plan for normal evidence validation, not accepted graph edges.
    Legacy single decisions keep their meaning and unspecified completeness.
    """
    decoded=handles.decode(data);plans={}
    for tid,d in decoded.get('decisions',{}).items():
        if tid not in packets:raise ValueError('unknown local task')
        packet=packets[tid]
        allowed={packet['target'],*packet['candidates']}
        allowed.update(x for children in packet['selectable_children'].values() for x in children)
        connections=d.get('connections',[d] if d.get('status')=='connected' else [])
        for edge in connections:
            if not {edge['from_id'],edge['to_id']}<=allowed:raise ValueError('endpoint outside comparison packet')
            if packet['target'] not in (edge['from_id'],edge['to_id']) and not set(packet['selectable_children'].get(packet['target'],[])).intersection((edge['from_id'],edge['to_id'])):
                raise ValueError('connection does not touch target scope')
        plans[tid]=dict(connections=deepcopy(connections),coverage=d.get('coverage','unspecified'),
            status='proposal_requires_evidence_validation',promote_to_parent=False)
    return plans
