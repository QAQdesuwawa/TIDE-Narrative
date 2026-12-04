"""Versioned first-pass scene progression and environmental materials."""
from copy import deepcopy
from .scene_episodes import accept_scenes

from .first_prompt_r59 import SYSTEM  # Legacy runners retain their request contract.

def accept(packet,data,*,world_units=()):
    version=data.get('version')
    if version=='r60':
        from .world_materials import accept_world
        return accept_world(packet,data,accept)
    if version not in (None,'r59'):raise ValueError('first version')
    if version=='r59' and set(data)!={'version','scenes'}:raise ValueError('first fields')
    rows=deepcopy(data['scenes'])
    if version=='r59':
        for i,row in enumerate(rows):
            if set(row)!={'units','background','time_notes','phases'}:raise ValueError('r59 scene fields')
            row['account']=f'场景{i+1}：阶段索引（本地生成）'
            for item in row['phases']+row['time_notes']:
                if item.get('placement') not in {'current','past','future','unknown'}:raise ValueError('r59 time position')
    source={u['id']:u for u in packet['units']}
    normalizations=[]
    bound_notes={}
    for row_index,row in enumerate(rows):
        for note_index,note in enumerate(row['time_notes']):
            if 'refs' in note:
                from .first_time_refs import bind_time_note
                bound_notes[(row_index,note_index)]=bind_time_note(source,row['units'],note)
        for note in row['time_notes']:
            if set(note)=={'units','account','placement','relation_to_scene'}:
                refs=note.pop('units')
                if not refs or not set(refs)<=set(row['units']):raise ValueError('time source')
                note['text']=[source[u]['text'] for u in refs]
                normalizations.append(dict(kind='time_source_units',units=refs))
    scene_inputs=[]
    for i,row in enumerate(rows):
        item={k:deepcopy(row[k]) for k in ('units','account','time_notes')}
        item['time_notes']=[n for j,n in enumerate(item['time_notes']) if (i,j) not in bound_notes]
        scene_inputs.append(item)
    base=accept_scenes(packet,{'scenes':scene_inputs})
    for i,(scene,row) in enumerate(zip(base['scenes'],rows)):
        legacy=iter(scene['time_notes']);notes=[]
        for j,raw_note in enumerate(row['time_notes']):
            note=bound_notes.get((i,j))
            if note is None:note=next(legacy)
            else:normalizations.append({'kind':'time_source_refs','original':deepcopy(raw_note),'source_refs':deepcopy(note['source_refs'])})
            note['id']=f"{scene['id']}:t{j+1:03d}";notes.append(note)
        scene['time_notes']=notes
    source={u['id']:u for u in packet['units']}
    previous=None
    for scene,row in zip(base['scenes'],rows):
        background=[]
        for j,b in enumerate(row.get('background',[])):
            if set(b)!={'units','content'} or not b['units'] or not set(b['units'])<=set(scene['units']):raise ValueError('background source')
            if not isinstance(b['content'],str) or not b['content'].strip():raise ValueError('background content')
            background.append(dict(b,id=f"{scene['id']}:background{j+1:03d}",source_units=[deepcopy(source[u]) for u in b['units']]))
        scene['background']=background
        scene['background_status']='declared' if 'background' in row else 'not_declared'
        phases=[];covered=set()
        for i,phase in enumerate(row['phases']):
            if set(phase)!={'units','account','placement','relation_to_previous','environment'}:raise ValueError('phase fields')
            if not phase['units'] or not set(phase['units'])<=set(scene['units']):raise ValueError('phase source')
            if phase['placement'] not in {'current','past','future','hypothetical','unknown'}:raise ValueError('phase time')
            rel=phase['relation_to_previous']
            if rel not in {'after','before','overlaps','unknown'} or (previous is None and rel!='unknown'):raise ValueError('phase relation')
            if not isinstance(phase['account'],str) or not phase['account'].strip():raise ValueError('phase account')
            key=f"{scene['id']}:phase{i+1:03d}"
            phase.update(id=key,previous=previous)
            for j,env in enumerate(phase['environment']):
                if set(env)!={'units','kind','content'} or env['kind'] not in {'state','change'}:raise ValueError('environment fields')
                if not env['units'] or not set(env['units'])<=set(phase['units']):raise ValueError('environment source')
                if not isinstance(env['content'],str) or not env['content'].strip():raise ValueError('environment content')
                env.update(id=f'{key}:env{j+1:03d}',source_units=[deepcopy(source[u]) for u in env['units']])
            covered.update(phase['units']);phases.append(phase);previous=key
        missing=set(scene['units'])-covered
        if missing-set(world_units):raise ValueError('phase coverage')
        if missing:scene['world_only_units']=[u for u in scene['units'] if u in missing]
        scene['phases']=phases
    if version=='r59':
        base['contract_version']='r59'
        for scene in base['scenes']:
            scene['navigation']={'kind':'local_phase_index','phases':[p['id'] for p in scene['phases']]}
            scene['account']=' → '.join(scene['navigation']['phases'])
    base['schema']='scene-progression-v2'
    base['normalizations']=normalizations
    base['coverage_receipt']={'source_units_covered':True,'semantic_coverage_verified':False}
    return base

def second_packet(packet,result):
    source={u['id']:u for u in packet['units']}
    return {'entities':[dict(id=e['id'],names=deepcopy(e['names'])) for e in packet['entities']],'scenes':[dict(id=s['id'],context=s['account'],time_notes=deepcopy(s['time_notes']),phases=deepcopy(s['phases']),passages=[dict(id=u,text=source[u]['text']) for u in s['units']]) for s in result['scenes']]}


def annotation_packet(packet,result):
    """Compact second-stage input; all full sources and bindings stay in result."""
    scenes=[]
    for scene in second_packet(packet,result)['scenes']:
        original=next(s for s in result['scenes'] if s['id']==scene['id'])
        phases=[]
        for phase in scene['phases']:
            phases.append({k:deepcopy(phase[k]) for k in ('units','account','placement','relation_to_previous')})
            phases[-1]['environment']=[{k:deepcopy(e[k]) for k in ('units','kind','content')} for e in phase['environment']]
        scenes.append(dict(id=scene['id'],environment_subject=scene['id']+':environment',context=scene['context'],
            time_notes=[{k:deepcopy(n[k]) for k in ('account','placement','relation_to_scene')} for n in scene['time_notes']],
            phases=phases,background=[{k:deepcopy(b[k]) for k in ('units','content')} for b in original.get('background',[])],
            background_status=original.get('background_status','not_declared'),passages=scene['passages']))
    out=dict(entities=[dict(id=e['id'],names=deepcopy(e['names'])) for e in packet['entities']],scenes=scenes)
    if 'world' in result:out['world']=deepcopy(result['world'])
    return out


def archive_result(packet, result):
    """Keep first-stage material fields intact across storage and mounting."""
    archive=deepcopy(packet)
    archive.update(deepcopy(result))
    archive['annotation_packet']=annotation_packet(packet,result)
    return archive
