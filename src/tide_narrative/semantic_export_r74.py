"""Deterministic R74 adapters to the existing retrieval and evidence-loop ports.

System candidates can be investigated. Character grants require explicit
acceptance records; source binding is not a semantic acceptance decision.
"""
from copy import deepcopy
from .retrieval import EvidenceRetriever


def bundle(result):
    groups = {}
    for node in result['nodes']:
        if node['status'] != 'candidate':
            continue
        groups.setdefault(node['interaction'], []).append(node)
    scene_rows, scope_rows = [], []
    for group, nodes in groups.items():
        gid = 'interaction:'+str(group)
        contexts = list({str(x):x for n in nodes for x in n['time_context']}.values())
        scene_rows.append(dict(id=gid,time_notes=contexts,order='confirmed_stage_constraints_and_source_navigation',
                               archive_schema=result['archive'].get('schema'),authority='system_candidate'))
        scopes = []
        for n in nodes:
            scopes.append(dict(id=n['id'],content=n['content'],source_refs=deepcopy(n['evidence']),
                owners=deepcopy(n['owners']),objects=deepcopy(n['objects']),acquisitions=deepcopy(n['acquisitions']),
                temporal_notes=deepcopy(n['temporal_notes']),time_context=deepcopy(n['time_context']),
                auxiliary=deepcopy(n['auxiliary']),quotes=deepcopy(n['quotes']),authority='system_candidate',
                **{k:deepcopy(n[k]) for k in ('content_scope','view_subject') if k in n}))
        scope_rows.append(dict(id=gid,scopes=scopes))
    return dict(schema='two-pass-bundle-r74-adapter',scene_material={'scenes':scene_rows},
                scoped_material={'scenes':scope_rows},world=deepcopy(result['archive'].get('world',[])),
                candidate_relations=deepcopy(result['relations']),
                contextual_references=deepcopy(result['archive'].get('contextual_references',[])),
                context_bindings=deepcopy(result['archive'].get('context_bindings',[])),
                context_binding_reviews=deepcopy(result['archive'].get('context_binding_reviews',[])))


def third_stage_scopes(result, extraction):
    if not extraction:
        raise ValueError('immutable extraction identity required')
    return {EvidenceRetriever.key(extraction,s['id']):dict(deepcopy(s),id=EvidenceRetriever.key(extraction,s['id']))
            for scene in bundle(result)['scoped_material']['scenes'] for s in scene['scopes']}


def install_reviewed_projection(retriever, extraction, result, delivery_id, *, known_at, acceptance):
    if acceptance.get('status')!='accepted' or acceptance.get('delivery_id')!=delivery_id or not acceptance.get('basis'):
        raise ValueError('explicit semantic acceptance receipt required')
    found = [d for d in result['deliveries'] if d['id']==delivery_id]
    if len(found)!=1:
        raise ValueError('delivery absent or ambiguous')
    d=found[0]
    if d['entity'].startswith('context-ref:'):
        raise ValueError('contextual recipient needs an identity binding before individual projection')
    retriever.add_projection(id=EvidenceRetriever.key(extraction,d['id']),scope=EvidenceRetriever.key(extraction,d['content_ref']),
        character=d['entity'],content=d['content'],modes=d['modes'],known_at=known_at,review='accepted')
    return dict(delivery_id=delivery_id,acceptance=deepcopy(acceptance),known_at=known_at)
