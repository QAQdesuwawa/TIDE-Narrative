"""Read-only identity endpoints backed by registered people or local equations."""
import json
from copy import deepcopy
from .local_reference_materials import build
from .pipeline import digest

def catalog(index, versions):
    endpoints={};aliases={}
    key=lambda v,l,i:json.dumps([v,l,i],ensure_ascii=False)
    for v in versions:
        snapshot=json.loads(index.db.execute('SELECT payload FROM snapshots WHERE version=?',(v,)).fetchone()[0])
        for row in index.browse(v,'person'):
            sid=key(v,'person',row['id']);endpoints[sid]=dict(layer='person',payload=deepcopy(row['payload']),body=row['body'])
            aliases[(v,row['id'])]=sid
        view=build(snapshot);groups={m['reference'] for m in view['memberships']}
        # Preserve model-selected objects as local candidates. A memory owner
        # is not the object described in that memory. Never merge by spelling.
        for node in snapshot.get('nodes',[]):
            for position,obj in enumerate(node.get('objects',[])):
                if obj.get('entity') or not obj.get('surface'):continue
                evidence=deepcopy(node.get('evidence',[]))
                if not evidence:continue
                units={u['id']:u['text'] for u in snapshot['archive']['units']}
                for ref in evidence:
                    text=units[ref['source']]
                    ref.setdefault('start',0);ref.setdefault('end',len(text))
                    ref.setdefault('quote',text[ref['start']:ref['end']])
                oid='object-ref:'+digest([node['id'],position,obj['surface'],obj.get('role')])
                sid=key(v,'reference',oid)
                endpoints[sid]=dict(layer='reference',body=obj['surface'],payload=dict(
                    id=oid,names=[obj['surface']],source_refs=evidence,
                    role=obj.get('role'),material_id=node['id'],object_position=position,
                    authority='second_stage_object_candidate_not_identity',identity_subject_type='unspecified'))
                aliases[(v,oid)]=sid
        for g in view['groups']:
            refs=[r for r in g['references'] if r['id'] not in groups]
            if not refs:continue
            registered=[key(v,'person',e) for e in g['registered_entities'] if key(v,'person',e) in endpoints]
            sid=registered[0] if registered else key(v,'reference',g['id'])
            evidence=[]
            for r in refs:
                for o in r.get('occurrences',[]):
                    for p in o['source_refs']:
                        if p not in evidence:evidence.append(deepcopy(p))
            names=list(dict.fromkeys(r['surface'] for r in refs))
            if sid not in endpoints:
                endpoints[sid]=dict(layer='reference',body=' / '.join(names),payload=dict(id=g['id'],names=names,source_refs=evidence,reference_ids=[r['id'] for r in refs],authority='local_reference_candidate_not_registered_person',identity_subject_type='unspecified'))
            else:
                payload=endpoints[sid]['payload'];existing=payload.setdefault('source_refs',[])
                existing.extend(p for p in evidence if p not in existing)
            for r in refs:aliases[(v,r['id'])]=sid
        for row in index.browse(v,'reference'):
            if row['payload'].get('authority')!='model_selected_source_reference_not_identity':continue
            sid=key(v,'reference',row['id'])
            endpoints[sid]=dict(layer='reference',body=row['body'],payload=deepcopy(row['payload']))
            aliases[(v,row['id'])]=sid
    return endpoints,aliases
