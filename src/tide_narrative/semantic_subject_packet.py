"""Preserve entity proposal authority in the model packet; no identity inference."""
from copy import deepcopy


def mount_subjects(wire, archive):
    rows = wire.pop('主体称呼', None)
    if rows is None:
        rows = wire.get('系统主体标识', [])
    entities = {e['id']: e for e in archive['entities']}
    bindings = archive.get('model_subject_bindings', {})
    mounted = []
    receipts = []
    for row in rows:
        handle = row.get('标识', row.get('称呼'))
        entity_id = bindings.get(handle)
        if entity_id not in entities:
            raise ValueError('subject handle missing local entity binding: ' + str(handle))
        entity = entities[entity_id]
        status = entity.get('status', 'unspecified')
        quotes = list(dict.fromkeys(r['quote'] for r in entity.get('source_refs', []) if r.get('quote')))
        mounted.append(dict(标识=handle, 系统别名=deepcopy(entity['names']), 登记状态=status,
                            登记依据=quotes))
        receipts.append(dict(handle=handle, entity=entity_id, status=status,
                             source_refs=deepcopy(entity.get('source_refs', []))))
    wire['系统主体标识'] = mounted
    archive['subject_packet_receipt'] = dict(version='authority-v1', entries=receipts,
        semantics='registration_is_not_confirmed_identity_or_character_knowledge')
    return wire
