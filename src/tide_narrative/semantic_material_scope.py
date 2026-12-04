"""Restrict source lookup to the exact materials sent in this request."""
from copy import deepcopy


def for_packet(archive, packet):
    by_text = {}
    for unit in archive['units']:
        by_text.setdefault(unit['text'].strip(), []).append(unit['id'])
    selected = []
    source = {u['id']:u for u in archive['units']}
    scene_by_environment = {s['id']+':environment':s for s in archive.get('scenes',[])}
    for scene in packet['有序场景']:
        bound = scene_by_environment.get(archive.get('model_subject_bindings',{}).get(scene.get('环境主体')))
        ids = bound['units'] if bound else []
        items = scene['连续材料']
        exact_order = len(ids)==len(items) and all(
            item['有界原文']=='【材料开始】\n'+source[uid]['text']+'\n【材料结束】'
            for uid,item in zip(ids,items))
        for pos,item in enumerate(items):
            raw = item['有界原文']
            prefix, suffix = '【材料开始】', '【材料结束】'
            if not raw.startswith(prefix) or not raw.endswith(suffix):
                raise ValueError('Material boundary unavailable; explicit source mapping required')
            matches = [ids[pos]] if exact_order else by_text.get(raw[len(prefix):-len(suffix)].strip(), [])
            if len(matches) != 1:
                raise ValueError('Material is not a unique exact source unit; explicit source mapping required')
            selected.extend(matches)
    local = deepcopy(archive)
    allowed = set(selected)
    local['units'] = [u for u in local['units'] if u['id'] in allowed]
    local['source_scope_receipt'] = dict(method='exact_packet_source_units', source_ids=selected,
                                        excluded_units=len(archive['units']) - len(local['units']))
    return local
