"""Assemble fixed-subject review tasks from retrieval orders, not semantic guesses."""
from copy import deepcopy
from math import isfinite


def build_review_packet(source, materials, rankings):
    known={s['id'] for scene in materials['scenes'] for s in scene['scopes']}
    tasks={}
    for row in rankings:
        if row['target'] not in known or not set(row['scores'])<=known:
            raise ValueError('review source missing from supplied material')
        if any(not isfinite(v) for v in row['scores'].values()):
            raise ValueError('invalid review score')
        tasks[f'T{len(tasks)+1:03d}']=dict(this_content=row['target'],candidates=[
            k for k in sorted(row['scores'],key=lambda k:(-row['scores'][k],k)) if k!=row['target']])
    return dict(entities=deepcopy(source['entities']),units=deepcopy(source['units']),
                scenes=deepcopy(materials['scenes']),tasks=tasks)


def build_bundle_review_packet(bundle, rankings):
    """Preserve both extraction passes; no semantic reclassification here.

    Keep the legacy builder for exact replay. This is still a relation-review
    subtask, not an entity resolver or an acquisition inference workflow.
    """
    packet=build_review_packet(bundle['source'],bundle['scoped_material'],rankings)
    temporal=bundle['scene_material']
    index={scene['id']:scene for scene in temporal['scenes']}
    if len(index)!=len(temporal['scenes']) or set(index)!={s['id'] for s in packet['scenes']}:
        raise ValueError('scene passes disagree')
    for scene in packet['scenes']:
        original=index[scene['id']]
        # The generated account is deliberately not promoted to evidence.
        scene['source_units']=deepcopy(original['units'])
        scene['time_notes']=deepcopy(original['time_notes'])
    packet['temporal_reference']=deepcopy(temporal.get('reference'))
    packet['material_contract']={
        'version':'two-pass-relation-review-v2',
        'source_units':'原文依据',
        'scopes':'第二轮已整理的内容范围及多维分类，沿用，不重写',
        'time_notes':'第一轮时间解释及原文依据，未知仍未知，后续证据可纠正',
        'tasks':'只核对新增内容连接；不重新拆分，不判断角色知情',
        'candidate_order':'检索优先级，不是发生顺序或连接证据',
    }
    return packet
