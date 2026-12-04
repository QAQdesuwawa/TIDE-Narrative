"""Experimental explicit acquisition spans; no semantic inference or legacy grants."""
from copy import deepcopy
from hashlib import sha256

MODES = {'visual', 'auditory', 'feel', 'bodily', 'internal', 'reading', 'inferred', 'unspecified'}


def bind(record, selections, entity_ids):
    text = record['content']
    fragments, grants = {}, {}
    for selection in selections:
        if set(selection) != {'text', 'recipients'}:
            raise ValueError('selection fields')
        quote = selection['text']
        if not isinstance(quote, str) or not quote:
            raise ValueError('empty span')
        start = text.find(quote)
        if start < 0 or text.find(quote, start + 1) >= 0:
            raise ValueError('span must match uniquely')
        end = start + len(quote)
        identity = f"{record['id']}\0{text}\0{start}:{end}"
        key = 'span:' + sha256(identity.encode('utf-8')).hexdigest()[:24]
        fragments[key] = dict(id=key, start=start, end=end)
        if not selection['recipients']:
            raise ValueError('empty recipient assignment')
        for recipient in selection['recipients']:
            if set(recipient) != {'observer', 'modes'}:
                raise ValueError('recipient fields')
            observer, modes = recipient['observer'], recipient['modes']
            if observer not in entity_ids or not modes or set(modes) - MODES:
                raise ValueError('invalid recipient')
            grants.setdefault((key, observer), set()).update(modes)
    return dict(schema='explicit-acquisition-spans-v1', system_record=deepcopy(record),
                fragments=sorted(fragments.values(), key=lambda x: (x['start'], x['end'])),
                grants=[dict(fragment=k, observer=o, modes=sorted(m))
                        for (k, o), m in sorted(grants.items())])


def project(bound, observer):
    if bound['schema'] != 'explicit-acquisition-spans-v1':
        raise ValueError('span contract')
    record = bound['system_record']
    out = []
    for fragment in bound['fragments']:
        edges = [e for e in bound['grants'] if e['fragment'] == fragment['id'] and e['observer'] == observer]
        if edges:
            out.append(dict(fragment=fragment['id'], record=record['id'],
                            interaction=record.get('interaction'),
                            phase_refs=deepcopy(record.get('phase_refs', [])),
                            subjects=[s['entity'] for s in record.get('subjects', [])],
                            content=record['content'][fragment['start']:fragment['end']],
                            modes=sorted({m for e in edges for m in e['modes']})))
    return out
