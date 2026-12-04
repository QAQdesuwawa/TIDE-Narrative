"""Source-bound world observations and receipt-driven persistent versions.
No semantic identity, chronology or character knowledge is inferred here.
"""
from copy import deepcopy
from hashlib import sha256
import json
from pathlib import Path


def identity(value):
    return sha256(json.dumps(value, ensure_ascii=False, sort_keys=True, separators=(',', ':')).encode()).hexdigest()[:24]


def accept_world(packet, data, legacy_accept):
    if set(data) != {'version', 'scenes', 'world'} or not isinstance(data['world'], list):
        raise ValueError('world first fields')
    scenes = deepcopy(data['scenes'])
    for scene in scenes:
        if set(scene) != {'units', 'time_notes', 'phases'}:
            raise ValueError('r60 scene fields')
        scene['background'] = []
    world_units={u for row in data['world'] for u in row.get('units',[])}
    result = legacy_accept(packet, {'version': 'r59', 'scenes': scenes},world_units=world_units)
    namespace = identity(packet['units'])
    source = {u['id']: u for u in packet['units']}
    rows = []
    for raw in data['world']:
        if set(raw) != {'units', 'content', 'kind', 'placement', 'time_context'}:
            raise ValueError('world fields')
        if not isinstance(raw['units'], list) or not raw['units'] or not set(raw['units']) <= set(source):
            raise ValueError('world source')
        if raw['kind'] not in {'state', 'change', 'unknown'} or raw['placement'] not in {'current', 'past', 'future', 'unknown'}:
            raise ValueError('world time/kind')
        if not isinstance(raw['content'], str) or not raw['content'].strip() or not isinstance(raw['time_context'], str):
            raise ValueError('world content')
        rows.append(dict(deepcopy(raw), id='world-observation:'+identity([namespace,raw]), subject='world',
                         source_units=[deepcopy(source[u]) for u in raw['units']],
                         source_namespace=namespace,
                         provenance_index=[{'scene':s['id'], 'phase':p['id'], 'units':[u for u in raw['units'] if u in p['units']]}
                            for s in result['scenes'] for p in s['phases'] if set(raw['units']) & set(p['units'])]))
    result.update(contract_version='r60', world=rows, world_subject={'id':'world','kind':'world'}, source_namespace=namespace)
    return result


class WorldStore:
    """One file per corpus. Append observations; links require explicit receipts."""
    def __init__(self, path):
        self.path=Path(path)
        self.data=json.loads(self.path.read_text(encoding='utf8')) if self.path.exists() else {
            'schema':'world-store-v1','subject':'world','observations':{},'segments':{},'receipts':{},'event_index':[]}
        if self.data.get('schema')!='world-store-v1':raise ValueError('world store schema')

    def save(self):
        from .pipeline import atomic
        self.path.parent.mkdir(parents=True,exist_ok=True)
        atomic(self.path,self.data)

    def ingest(self,result):
        observations=deepcopy(self.data['observations'])
        for row in result.get('world',[]):
            key=row['id']
            if key in observations and observations[key]!=row:raise ValueError('world observation collision')
            observations[key]=deepcopy(row)
        self.data['observations']=observations
        self.save()

    def confirm(self, relation, observation, receipt, segment=None):
        """Apply upstream accepted semantic decision; never classify raw prose."""
        if relation not in {'start','support','change'}:raise ValueError('world relation')
        if not isinstance(receipt,dict) or not receipt.get('id') or not receipt.get('evidence'):raise ValueError('confirmation receipt required')
        row=self.data['observations'][observation]
        op={'relation':relation,'observation':observation,'segment':segment,'receipt':deepcopy(receipt)}
        rid=receipt['id']
        if rid in self.data['receipts']:
            old=self.data['receipts'][rid]
            if old['operation']!=op:raise ValueError('receipt conflict')
            return old['result']
        if relation=='start':
            if segment is not None:raise ValueError('start predecessor')
            key='world-segment:'+identity(observation)
            if key in self.data['segments']:raise ValueError('already started')
        else:
            if segment not in self.data['segments']:raise ValueError('unknown world segment')
            if relation=='change':
                if row['kind']!='change':raise ValueError('change evidence required')
                if any(v['previous']==segment for v in self.data['segments'].values()):raise ValueError('successor already confirmed')
                if observation in self.data['segments'][segment]['evidence']:raise ValueError('same observation is not new change')
            key=segment if relation=='support' else 'world-segment:'+identity([segment,observation])
        if relation=='support':
            if observation not in self.data['segments'][key]['evidence']:self.data['segments'][key]['evidence'].append(observation)
        else:
            self.data['segments'][key]={'id':key,'subject':'world','basis':observation,'evidence':[observation],
                'previous':segment,'time':{'placement':row['placement'],'context':row['time_context']},'receipt':rid}
        self.data['receipts'][rid]={'operation':op,'result':key}
        self.save()
        return key

    def index_event(self,segment,event_ref,receipt):
        if segment not in self.data['segments']:raise ValueError('unknown world segment')
        if not isinstance(event_ref,dict) or not event_ref.get('namespace') or not event_ref.get('id'):raise ValueError('event identity')
        if not isinstance(receipt,dict) or not receipt.get('id') or not receipt.get('evidence'):raise ValueError('event receipt required')
        item={'segment':segment,'event':deepcopy(event_ref),'receipt':deepcopy(receipt)}
        if item not in self.data['event_index']:self.data['event_index'].append(item)
        self.save()

    def pending(self):
        bound={o for s in self.data['segments'].values() for o in s['evidence']}
        return [o for o in self.data['observations'] if o not in bound]
