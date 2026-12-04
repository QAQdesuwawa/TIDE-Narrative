"""Restore structural wrappers, retaining unassigned source without semantic claims."""
from copy import deepcopy
import re

def restore(packet,data):
    packet=deepcopy(packet);data=deepcopy(data);audit=[]
    excluded=[u for u in packet['units'] if re.match(r'^\s*PS[：:]\s*.*(?:求推荐票|求月票|求收藏)',u['text'],re.I) or re.fullmatch(r'\s*[.…]{3,}\s*',u['text'])]
    omit={u['id'] for u in excluded};packet['units']=[u for u in packet['units'] if u['id'] not in omit]
    if excluded:audit.append(dict(kind='publication_or_separator_retained_outside_story',units=excluded))
    scenes=[];world=data.get('world',[]);predecessor_removed=False
    queue=list(data['scenes'])
    for s in queue:
        nested=[p for p in s.get('phases',[]) if 'phases' in p]
        if nested:
            queue.extend(nested);s['phases']=[p for p in s['phases'] if 'phases' not in p]
            audit.append(dict(kind='lift_explicit_scene_wrapper',units=[p['units'] for p in nested]))
        if 'world' in s:
            world.extend(s.pop('world'));audit.append(dict(kind='lift_world_wrapper'))
        if 'phases' not in s and set(s)=={'units','account','placement','relation_to_previous','environment'}:
            audit.append(dict(kind='wrap_explicit_phase_as_scene',units=s['units']))
            s=dict(units=list(s['units']),time_notes=[],phases=[s])
        if 'time_notes' not in s:s['time_notes']=[];audit.append(dict(kind='time_notes_not_declared'))
        s['units']=[u for u in s['units'] if u not in omit]
        retained_phases=[]
        for phase_index,phase in enumerate(s['phases']):
            original_phase=deepcopy(phase)
            phase['units']=[u for u in phase['units'] if u not in omit]
            if not phase['units'] and original_phase['units'] and set(original_phase['units'])<=omit:
                audit.append(dict(kind='publication_only_phase_retained_outside_story',proposal=original_phase))
                predecessor_removed=True
                continue
            if predecessor_removed:
                audit.append(dict(kind='predecessor_removed_no_new_time_edge',proposal=original_phase))
                phase['relation_to_previous']='unknown'
                predecessor_removed=False
            kept=[]
            for env in phase.get('environment',[]):
                if env.get('kind')=='unknown':
                    pending=dict(reason='environment_kind_unresolved',phase_units=deepcopy(phase['units']),
                                 phase_index=phase_index,proposal=deepcopy(env),status='pending_not_reclassified')
                    packet.setdefault('pending_environment_bindings',[]).append(pending)
                    audit.append(deepcopy(pending))
                    continue
                refs=env.get('units',[])
                if refs and set(refs)<=set(s['units']) and not set(refs)<=set(phase['units']):
                    pending=dict(reason='environment_evidence_outside_declared_phase',scene_units=deepcopy(s['units']),
                                 phase_units=deepcopy(phase['units']),phase_index=phase_index,proposal=deepcopy(env),
                                 status='pending_not_reassigned')
                    packet.setdefault('pending_environment_bindings',[]).append(pending)
                    audit.append(deepcopy(pending))
                else:kept.append(env)
            phase['environment']=kept
            retained_phases.append(phase)
        s['phases']=retained_phases
        if s['units']:scenes.append(s)
    covered={u for s in scenes for u in s['units']}
    missing=[u for u in packet['units'] if u['id'] not in covered]
    if missing:
        # Source preservation is not a semantic first-stage scene decision.
        ids=[u['id'] for u in missing]
        scenes.append(dict(units=ids,time_notes=[],phases=[dict(units=ids,account='未分配原文，时间与过程尚未判断：\n'+'\n'.join(u['text'] for u in missing),placement='unknown',relation_to_previous='unknown',environment=[])]))
        audit.append(dict(kind='unassigned_source_preserved_not_model_scene',units=ids))
    data.update(scenes=scenes,world=world)
    return packet,data,audit
