"""Mount accepted first-stage marks; never infer new semantic bindings."""
from copy import deepcopy
from . import material_annotations as annotations

from .ordered_materials import SYSTEM

def build_legacy(archive):
    source={u['id']:u for u in archive['units']};scenes=[];bindings={}
    from .world_materials import identity
    current_namespace=identity(archive['units'])
    for scene in archive['scenes']:
        env_subject=scene['id']+':environment';passages=[]
        for uid in scene['units']:
            marks=[]
            for phase in scene['phases']:
                if uid in phase['units']:
                    marks.append(dict(kind='phase',id=phase['id']))
                    for env in phase['environment']:
                        if uid in env['units']:
                            marks.append(dict(kind=env['kind'],id=env['id'],environment_subject=env_subject,content=env['content']))
                            bindings[env['id']]=deepcopy(env)
            for bg in scene.get('background',[]):
                if uid in bg['units']:
                    marks.append(dict(kind='background',id=bg['id'],content=bg['content']))
                    bindings[bg['id']]=deepcopy(bg)
            for world in archive.get('world',[]):
                if world.get('source_namespace')!=current_namespace:continue
                if uid in world['units']:
                    marks.append(dict(kind='world_reference',id=world['id'],world_subject='world',content=world['content'],placement=world['placement'],time_context=world['time_context']))
                    bindings[world['id']]=deepcopy(world)
            for note in scene.get('time_notes',[]):
                if any(r['source']==uid for r in note.get('source_refs',[])):
                    marks.append(dict(kind='time_note',id=note['id'],content=note['account'],placement=note['placement'],relation_to_scene=note['relation_to_scene']))
                    bindings[note['id']]=deepcopy(note)
            passages.append(dict(id=uid,text=source[uid]['text'],marks=marks))
        timeline=[{k:deepcopy(p[k]) for k in ('id','placement','relation_to_previous','previous')} for p in scene['phases']]
        scenes.append(dict(id=scene['id'],timeline=timeline,passages=passages))
    wire=dict(entities=[dict(id=e['id'],names=deepcopy(e['names'])) for e in archive['entities']],scenes=scenes)
    local=deepcopy(archive)
    local['mounted_bindings']=bindings
    # Existing reducer consumes local full phase identities, not model-repeated IDs.
    local['annotation_packet']=dict(scenes=[dict(s,id=s['id'],environment_subject=s['id']+':environment',phases=deepcopy(archive['scenes'][i]['phases'])) for i,s in enumerate(scenes)])
    return wire,local


def build(archive):
    from .ordered_materials import build as ordered_build
    return ordered_build(archive)
