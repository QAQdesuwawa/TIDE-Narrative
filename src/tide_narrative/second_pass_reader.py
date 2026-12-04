"""Separate the model's entity index from the full local provenance archive."""
from copy import deepcopy


def compact_reader(packet):
    out = deepcopy(packet)
    if 'entities' not in packet:
        return out
    out['entities'] = [dict(id=e['id'], names=deepcopy(e['names'])) for e in packet['entities']]
    return out
