"""Bridge stored viewpoint records to version-scoped candidate memories."""
import json
from copy import deepcopy
from .identity_presentation import IdentityViews, render_task
from .pipeline import digest


def restore(bundle):
    registry=IdentityViews(bundle['scopes'],bundle.get('before',[]))
    for row in bundle.get('views',[]):registry.add_view(**row)
    for row in bundle.get('names',[]):
        if row.get('mode')=='reference':registry.add_reference_label(**{k:v for k,v in row.items() if k not in {'mode','authority'}})
        else:registry.add_name(**row)
    for row in bundle.get('revelations',[]):registry.add_revelation(**row)
    registry.entity_sets=deepcopy(bundle.get('entity_sets',{}))
    return registry


def present(memories,bundle=None):
    """Original candidates stay intact; only bound presentations are consumable.

    IDs are full version-scoped IDs, including the observer before identity union.
    Appending future observations never changes the historical rendering time.
    """
    result=deepcopy(memories);pending=[];ready=[];scoped=[];scope_pending=[]
    registry=restore(bundle) if bundle is not None else None
    decisions=bundle.get('bindings',{}) if bundle is not None else {}
    for person in result['characters']:
        for episode in person['episodes']:
            for memory in episode['memories']:
                projection=(bundle or {}).get('projections',{}).get(memory['id'])
                if (projection and projection['content_hash']==digest(memory['content'])
                        and projection['observer']==memory['observer'] and projection['at']==memory['event']):
                    scoped.append(dict(id=memory['id'],observer=memory['observer'],at=memory['event'],
                        content=memory['content'],authority='second_stage_explicit_projection_candidate',
                        source=deepcopy(projection['source'])))
                else:
                    scope_pending.append(dict(id=memory['id'],reason='explicit_projection_lineage_missing_or_stale'))
                decision=decisions.get(memory['id'])
                reason=None
                if decision is None:reason='historical_name_binding_not_recorded'
                elif decision.get('content_hash')!=digest(memory['content']):reason='stale_name_binding'
                elif decision.get('observer')!=memory['observer'] or decision.get('at')!=memory['event']:
                    reason='name_binding_scope_mismatch'
                elif decision.get('status')!='bound':reason='name_binding_pending'
                else:
                    task=dict(content=memory['content'],observer=memory['observer'],at=memory['event'])
                    try:
                        content=render_task(task,decision['mentions'],registry)
                        memory['presentation']=dict(status='bound',content=content,at=memory['event'])
                        ready.append(dict(id=memory['id'],observer=memory['observer'],at=memory['event'],content=content))
                    except (ValueError,KeyError) as exc:reason=str(exc)
                if reason:
                    memory['presentation']=dict(status='pending',reason=reason)
                    pending.append(dict(id=memory['id'],reason=reason))
    result['identity_presentation']=dict(ready=ready,pending=pending,
        original_content_is_candidate=True,system_identity_does_not_establish_name_knowledge=True,
        binding_diagnostics=deepcopy((bundle or {}).get('binding_diagnostics',[])))
    result['scoped_delivery']=dict(ready=scoped,pending=scope_pending,
        content_unchanged=True,semantic_acceptance=False,
        naming_diagnostics_are_separate=True)
    return result


def from_index(index,versions):
    """Adapt explicit second-stage name judgments, without inferring new ones."""
    from .scene_linking import key
    bundle=dict(scopes={},before=[],views=[],names=[],revelations=[],bindings={},entity_sets={},projections={},binding_diagnostics=[])
    from .identity_catalog import catalog
    _,identity_aliases=catalog(index,versions)
    seen=set()
    for version in versions:
        from .source_repair import effective_snapshot
        snapshot=effective_snapshot(index,version)
        nodes={n['id']:n for n in snapshot['nodes']}
        originals={d['id']:d for d in snapshot['deliveries']}
        for row in index.browse(version,'acquisition'):
            d=row['payload'];records=d.get('name_bindings',[])
            at=key(version,'event',d['content_ref']);observer=identity_aliases.get((version,d['entity']),key(version,'person',d['entity']))
            tid=key(version,'acquisition',d['id']);mentions=[];valid=True
            node=nodes.get(d['content_ref'],{})
            original=originals.get(d['id'],{})
            stable=('id','entity','content_ref','content','modes','time_context')
            if (node.get('status')!='held' and node.get('evidence')
                    and all(original.get(k)==d.get(k) for k in stable)
                    and any(r.get('scope_source')=='explicit_model_projection'
                        and r.get('entity')==d['entity'] and r.get('content')==d['content']
                        for r in node.get('acquisitions',[]))):
                bundle['projections'][tid]=dict(content_hash=digest(d['content']),observer=observer,at=at,
                    source=dict(version=version,delivery=d['id'],node=d['content_ref'],
                        raw_output_hash=digest(snapshot['raw_output'])))
            if not records:continue
            scope=bundle['scopes'].setdefault(at,dict(source_refs=[]))
            for b in records:
                if b['observer']!=d['entity']:valid=False;continue
                label=b['label'];offsets=[i for i in range(len(d['content'])) if d['content'].startswith(label,i)]
                # A local match binds characters, not semantic identity. Repeated
                # text or quoted mentions need a more specific existing judgment.
                if len(offsets)!=1:
                    valid=False
                    bundle['binding_diagnostics'].append(dict(delivery=tid,label=label,
                        entity=b['entity'],reason='label_absent_from_projection' if not offsets else 'label_repeated_in_projection',
                        authority='metadata_alignment_not_semantic_failure'))
                    continue
                pos=offsets[0]
                if any(d['content'].rfind(a,0,pos)>d['content'].rfind(z,0,pos) for a,z in [('“','”'),('「','」'),('『','』')]):
                    valid=False;continue
                for ref in b['evidence']:
                    if ref not in scope['source_refs']:scope['source_refs'].append(deepcopy(ref))
                evidence=[dict(scope=at,quote=r['quote']) for r in b['evidence']]
                target=key(version,'person',b['entity'])
                if b.get('entities'):
                    target=key(version,'entity-set',b['entity'])
                    bundle['entity_sets'][target]=[key(version,'person',x) for x in b['entities']]
                vid='view:'+digest([observer,at,b['entity']]);nid='name:'+digest([vid,label,evidence])
                if vid not in seen:
                    bundle['views'].append(dict(id=vid,observer=observer,entity=target,anchor=at,evidence=evidence));seen.add(vid)
                if nid not in seen:
                    bundle['names'].append(dict(id=nid,view=vid,at=at,label=label,mode='reference',evidence=evidence));seen.add(nid)
                mentions.append(dict(text=label,occurrence=0,role='narrative',view=vid,name=nid))
            bundle['bindings'][tid]=dict(status='bound' if valid and mentions else 'pending',observer=observer,at=at,
                content_hash=digest(d['content']),mentions=mentions)
    from .presentation_receipts import mount
    return mount(index,versions,bundle)
