"""Chapter-contiguous reading plus tasks; local storage is not a model packet."""
from copy import deepcopy
import json


def build(loop,payload):
    units=[u for u in loop.result['archive']['units'] if not u.get('temporary_scope')]
    # Register complete current-chapter evidence through the existing read port.
    raw_rows=loop.read([loop.source_keys[u['id']] for u in units])
    sources=[dict(source=u['id'],text=u['text'],proof_id=r['sources'][0]['proof_id']) for u,r in zip(units,raw_rows)]
    material_rows={};proofs={}
    def proof(p):
        if 'proof_id' in p:
            key=p['proof_id']
            proofs[key]={k:deepcopy(p[k]) for k in ('source','start','end')}
            return key
        return {k:deepcopy(p[k]) for k in ('source','start','end') if k in p}
    def visit(v):
        if isinstance(v,dict):
            if 'id' in v and 'sources' in v and 'content' in v:
                row=dict(id=v['id'],source_proofs=[proof(p) for p in v['sources']])
                if v.get('kind')!='source_only':row['content']=v['content']
                for k in ('time_context','temporal_notes','authority','chain_access'):
                    if k in v:row[k]=deepcopy(v[k])
                material_rows[v['id']]=row
                return {'material_ref':v['id']}
            return {k:visit(x) for k,x in v.items()}
        if isinstance(v,list):return [visit(x) for x in v]
        return deepcopy(v)
    initial=payload['initial_material']
    visit(initial)
    history=visit(payload.get('history',[]))
    entities=deepcopy(initial.get('entities',loop.tool({'tool':'entities'})['result']))
    for e in entities:
        refs=e.pop('source_refs',[])
        e['source_spans']=list({json.dumps(proof(r),sort_keys=True):proof(r) for r in refs}.values())
    order={u['id']:i for i,u in enumerate(units)}
    def position(m):
        spans=[proofs[k] for k in m['source_proofs'] if isinstance(k,str) and k in proofs]
        return min((order.get(r['source'],len(order)),r['start']) for r in spans) if spans else (len(order),0)
    tasks=deepcopy(payload['tasks'])
    for task in tasks.values():
        # Retrieval query duplicates the reference surface and uses verbatim.
        # It stays local for search; all semantic inputs remain in the task.
        task.pop('query',None)
        ref=task['reference']
        task['comparison_candidates']=[dict(id=e['id'],names=e.get('names',[]),scope=e.get('scope'),source_spans=e.get('source_spans',[]),basis='same_surface_candidate_not_identity') for e in entities if e['id']!=ref['id'] and ref['surface'] in e.get('names',[])]
    return dict(wire_format='continuous-reference-reading-v1',
        reading_contract='continuous_source按本章原文顺序连续阅读；编号只是本地定位，不等于事件时间。tasks仅为待接关系，已有取得内容沿用。materials是已整理语义与来源索引；proof_spans将原proof_id绑定到continuous_source的source及字符区间，可直接引用；history的material_ref指向materials，不需重新拼文章。原始完整归档留在本地。',
        continuous_source=sources,tasks=tasks,
        initial_material=dict(materials=sorted(material_rows.values(),key=position),entities=entities,confirmed_references=deepcopy(initial.get('confirmed_references',[]))),
        proof_spans=proofs,history=history,phase=payload['phase'],
        remaining_investigation_calls=payload['remaining_investigation_calls'],
        character_memory_write_enabled=payload['character_memory_write_enabled'])
