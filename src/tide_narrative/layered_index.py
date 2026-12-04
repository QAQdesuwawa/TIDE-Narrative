"""Separate persisted indexes, explicit layer queries, no inferred semantic edges."""
import json, sqlite3, hashlib
from copy import deepcopy
from math import isfinite

LAYERS=('person','reference','world','environment','scene','event','acquisition')
def dump(x):return json.dumps(x,ensure_ascii=False,sort_keys=True)

class LayeredIndex:
    def __init__(self,path):
        self.db=sqlite3.connect(str(path))
        self.db.execute('CREATE TABLE IF NOT EXISTS snapshots (version TEXT PRIMARY KEY, digest TEXT, payload TEXT)')
        for layer in LAYERS:
            self.db.execute(f'CREATE TABLE IF NOT EXISTS {layer} (version TEXT,id TEXT,body TEXT,payload TEXT,PRIMARY KEY(version,id))')
        self.db.execute('CREATE TABLE IF NOT EXISTS source_index (version TEXT,layer TEXT,id TEXT,unit TEXT,PRIMARY KEY(version,layer,id,unit))')
        self.db.execute('CREATE INDEX IF NOT EXISTS source_lookup ON source_index(version,layer,unit)')
        self.db.execute('CREATE TABLE IF NOT EXISTS links (version TEXT,from_layer TEXT,from_id TEXT,to_layer TEXT,to_id TEXT,kind TEXT,PRIMARY KEY(version,from_layer,from_id,to_layer,to_id,kind))')
        self.db.execute('CREATE INDEX IF NOT EXISTS link_lookup ON links(version,from_layer,from_id,to_layer)')
        self.db.commit()
        # Older indexes may contain scene memberships from before source repair.
        if self.db.execute("SELECT 1 FROM sqlite_master WHERE name='source_repair_receipts'").fetchone():
            from .source_repair import refresh_process_index
            for (version,) in self.db.execute('SELECT DISTINCT version FROM source_repair_receipts').fetchall():
                refresh_process_index(self,version)
    def close(self):self.db.close()
    def accept_reference_result(self,version,result):
        from .accepted_reference_index import accept
        return accept(self,version,result)
    def accept_name_metadata(self,version,result):
        """Attach replayed explicit naming rows; preserve delivery/source identity."""
        original=json.loads(self.db.execute('SELECT payload FROM snapshots WHERE version=?',(version,)).fetchone()[0])
        if original.get('raw_output')!=result.get('raw_output') or original['archive']['units']!=result['archive']['units']:
            raise ValueError('name metadata source changed')
        old={d['id']:d for d in original['deliveries']};fresh={d['id']:d for d in result['deliveries']}
        strip=lambda d:{k:v for k,v in d.items() if k!='name_bindings'}
        if set(old)!=set(fresh) or any(strip(old[k])!=strip(fresh[k]) for k in old):raise ValueError('name replay changed deliveries')
        updates=[]
        for did,d in fresh.items():
            if not d.get('name_bindings'):continue
            current=self.get(version,'acquisition',did)
            if current.get('name_bindings') and current['name_bindings']!=d['name_bindings']:raise ValueError('existing name metadata conflict')
            updates.append((did,dict(current,name_bindings=deepcopy(d['name_bindings']))))
        with self.db:
            self.db.execute('CREATE TABLE IF NOT EXISTS name_metadata_receipts (id TEXT PRIMARY KEY,version TEXT,payload TEXT)')
            for did,payload in updates:
                receipt=dict(delivery=did,source_output_hash=hashlib.sha256(original['raw_output'].encode()).hexdigest(),name_bindings=payload['name_bindings'])
                rid=hashlib.sha256(dump([version,receipt]).encode()).hexdigest()
                self.db.execute('INSERT OR IGNORE INTO name_metadata_receipts VALUES (?,?,?)',(rid,version,dump(receipt)))
                self.db.execute('UPDATE acquisition SET payload=? WHERE version=? AND id=?',(dump(payload),version,did))
        return dict(deliveries=len(updates),naming_records=sum(len(p['name_bindings']) for _,p in updates))
    def _layer(self,layer):
        if layer not in LAYERS:raise ValueError('explicit valid layer required')
    def ingest(self,version,result):
        if not version:raise ValueError('version required')
        raw=dump(result);digest=hashlib.sha256(raw.encode()).hexdigest()
        old=self.db.execute('SELECT digest FROM snapshots WHERE version=?',(version,)).fetchone()
        if old:
            if old[0]!=digest:raise ValueError('immutable version changed; use a new version')
            self._ensure_process_index(version,result)
            self._ensure_reference_index(version,result)
            return self.counts(version)
        a=result['archive']
        with self.db:
            self.db.execute('INSERT INTO snapshots VALUES (?,?,?)',(version,digest,raw))
            def put(layer,id,body,payload,units=()):
                self.db.execute(f'INSERT INTO {layer} VALUES (?,?,?,?)',(version,id,body,dump(payload)))
                self.db.executemany('INSERT OR IGNORE INTO source_index VALUES (?,?,?,?)',[(version,layer,id,u) for u in set(units)])
            def link(fl,fi,tl,ti,kind):
                self.db.execute('INSERT OR IGNORE INTO links VALUES (?,?,?,?,?,?)',(version,fl,fi,tl,ti,kind))
            for e in a['entities']:put('person',e['id'],' '.join(e.get('names',[])),e)
            for w in a.get('world',[]):put('world',w['id'],w.get('content',''),w,w.get('units',[]))
            for scene in a.get('scenes',[]):
                for phase in scene.get('phases',[]):
                    # Stage context is not another inferred environment state.
                    payload=dict(scene=scene['id'],phase=deepcopy(phase),kind='existing_environment_stage',time_notes=scene.get('time_notes',[]))
                    text='\n'.join(u['text'] for u in a['units'] if u['id'] in phase['units'])
                    put('environment',phase['id'],text,payload,phase['units'])
            env_ids={p['id'] for s in a.get('scenes',[]) for p in s.get('phases',[])}
            event_ids={n['id'] for n in result['nodes']}
            people={e['id'] for e in a['entities']}
            for n in result['nodes']:
                put('event',n['id'],n['content'],n,[r['source'] for r in n['evidence']])
                for ctx in n.get('time_context',[]):
                    if ctx['phase'] in env_ids:link('environment',ctx['phase'],'event',n['id'],'source_stage_association')
                for field in ('owners','objects','acquisitions'):
                    for r in n[field]:
                        if r.get('entity') in people:link('person',r['entity'],'event',n['id'],field)
            for d in result['deliveries']:
                put('acquisition',d['id'],d['content'],d)
                if d['entity'] in people:link('person',d['entity'],'acquisition',d['id'],'stored_candidate_delivery')
                if d['content_ref'] in event_ids:link('event',d['content_ref'],'acquisition',d['id'],'projection_reference')
        self._ensure_process_index(version,result)
        self._ensure_reference_index(version,result)
        return self.counts(version)
    def _ensure_reference_index(self,version,result):
        # A scoped reference is indexable without asserting a person identity.
        with self.db:
            for ref in result['archive'].get('contextual_references',[]):
                self.db.execute('INSERT OR IGNORE INTO reference VALUES (?,?,?,?)',
                    (version,ref['id'],ref['surface'],dump(ref)))
                units={r['source'] for o in ref.get('occurrences',[]) for r in o['source_refs']}
                self.db.executemany('INSERT OR IGNORE INTO source_index VALUES (?,?,?,?)',
                    [(version,'reference',ref['id'],u) for u in units])
                for d in result['deliveries']:
                    if d['entity']==ref['id']:
                        self.db.execute('INSERT OR IGNORE INTO links VALUES (?,?,?,?,?,?)',
                            (version,'reference',ref['id'],'acquisition',d['id'],'scoped_candidate_delivery'))

    def counts(self,version):
        return {l:self.db.execute(f'SELECT count(*) FROM {l} WHERE version=?',(version,)).fetchone()[0] for l in LAYERS}
    def get(self,version,layer,id):
        self._layer(layer)
        row=self.db.execute(f'SELECT payload FROM {layer} WHERE version=? AND id=?',(version,id)).fetchone()
        if row is None:raise KeyError((version,layer,id))
        return json.loads(row[0])
    def browse(self,version,layer,*,ids=None,units=None):
        self._layer(layer)
        sql=f'SELECT id,body,payload FROM {layer} WHERE version=?';args=[version]
        if ids is not None:
            if not ids:return []
            sql+=' AND id IN ('+','.join('?' for _ in ids)+')';args.extend(ids)
        if units is not None:
            if not units:return []
            sql+=' AND id IN (SELECT id FROM source_index WHERE version=? AND layer=? AND unit IN ('+','.join('?' for _ in units)+'))';args.extend([version,layer,*units])
        return [dict(id=id,body=body,payload=json.loads(p)) for id,body,p in self.db.execute(sql+' ORDER BY id',args)]
    def follow(self,version,from_layer,id,to_layer):
        self._layer(from_layer);self._layer(to_layer);self.get(version,from_layer,id)
        rows=self.db.execute('SELECT to_id,kind FROM links WHERE version=? AND from_layer=? AND from_id=? AND to_layer=?',(version,from_layer,id,to_layer)).fetchall()
        return dict(items=self.browse(version,to_layer,ids=list({i for i,k in rows})),routes=[dict(id=i,kind=k) for i,k in rows],establishes_relations=False)
    def source_neighbors(self,version,from_layer,id,to_layer):
        self._layer(from_layer);self._layer(to_layer);self.get(version,from_layer,id)
        units=[r[0] for r in self.db.execute('SELECT unit FROM source_index WHERE version=? AND layer=? AND id=?',(version,from_layer,id))]
        return dict(items=self.browse(version,to_layer,units=units),route='shared_source_only',establishes_relations=False)
    def search(self,version,layer,query,*,semantic=None,ids=None,units=None):
        rows=self.browse(version,layer,ids=ids,units=units)
        documents={r['id']:r['body'] for r in rows}
        if semantic:
            result=semantic.search(query,documents)
            if not set(result.scores)<=set(documents) or any(not isfinite(v) for v in result.scores.values()):raise ValueError('search returned out-of-layer or invalid scores')
            scores=dict(result.scores);status=result.status;route='semantic'
        else:
            scores={id:1.0 for id,text in documents.items() if query and query in text};status='lexical_only';route='literal'
        return dict(layer=layer,items=[dict(**r,score=scores[r['id']]) for r in sorted(rows,key=lambda r:(-scores.get(r['id'],float('-inf')),r['id'])) if r['id'] in scores],status=status,route=route,establishes_relations=False)
    def character_materials(self,version,entity):
        # Never traverse person -> system events as if they were personal memory.
        return [r['payload'] for r in self.follow(version,'person',entity,'acquisition')['items']]

    def search_versions(self,versions,layer,query,*,semantic=None):
        """Explicit corpus selection; never pool different layers or ID namespaces."""
        self._layer(layer)
        if not versions:raise ValueError('explicit versions required')
        rows=[]
        for version in dict.fromkeys(versions):
            if not self.db.execute('SELECT 1 FROM snapshots WHERE version=?',(version,)).fetchone():raise KeyError(version)
            for row in self.browse(version,layer):
                rows.append(dict(**row,version=version,key=json.dumps([version,row['id']],ensure_ascii=False)))
        docs={r['key']:r['body'] for r in rows}
        if semantic:
            result=semantic.search(query,docs);scores=dict(result.scores);status=result.status
            if not set(scores)<=set(docs) or any(not isfinite(s) for s in scores.values()):raise ValueError('cross-version score scope')
        else:scores={k:1.0 for k,v in docs.items() if query and query in v};status='lexical_only'
        return dict(layer=layer,versions=list(dict.fromkeys(versions)),status=status,establishes_relations=False,
            items=[dict(**r,score=scores[r['key']]) for r in sorted(rows,key=lambda r:(-scores.get(r['key'],float('-inf')),r['key'])) if r['key'] in scores])

    def _ensure_process_index(self,version,result):
        """Derived navigation only. Existing stage grouping is not temporal proof."""
        self.db.execute('CREATE TABLE IF NOT EXISTS process_builds (version TEXT PRIMARY KEY, revision INTEGER)')
        if self.db.execute('SELECT 1 FROM process_builds WHERE version=?',(version,)).fetchone():return
        nodes=result['nodes'];groups={};assigned=set()
        for source_scene in result['archive'].get('scenes',[]):
            for phase in source_scene.get('phases',[]):
                members=[n for n in nodes if any(c.get('phase')==phase['id'] for c in n.get('time_context',[]))]
                if not members:continue
                key='scene:'+phase['id']
                groups[key]=dict(id=key,anchor=phase['id'],members=members,
                    basis='legacy_scene_group' if phase.get('kind')=='legacy_scene_navigation_not_temporal_claim' else 'existing_stage_group',
                    phase=phase,source_scene=source_scene['id'])
                assigned.update(n['id'] for n in members)
        # Missing stage association stays addressable, never silently disappears.
        for n in nodes:
            if n['id'] not in assigned:
                key='scene:unplaced:'+n['id']
                groups[key]=dict(id=key,anchor=None,members=[n],basis='unplaced_material',phase={},source_scene=None)
        with self.db:
            for key,g in groups.items():
                phase=g['phase'];members=g['members']
                payload=dict(id=key,member_ids=[n['id'] for n in members],environment_refs=[g['anchor']] if g['anchor'] else [],
                    grouping_basis=g['basis'],environment_binding='stage_navigation_not_entity_identity',
                    source_scene=g['source_scene'],placement=phase.get('placement','unknown'),
                    previous=phase.get('previous'),relation_to_previous=phase.get('relation_to_previous','unknown'),
                    member_order='stored_material_order_not_asserted_event_time',
                    temporal_constraints=[dict(event=n['id'],contexts=n.get('time_context',[]),notes=n.get('temporal_notes',[])) for n in members],
                    world_refs=[],establishes_knowledge=False)
                self.db.execute('INSERT INTO scene VALUES (?,?,?,?)',(version,key,'\n'.join(n['content'] for n in members),dump(payload)))
                units={r['source'] for n in members for r in n.get('evidence',[])}
                self.db.executemany('INSERT OR IGNORE INTO source_index VALUES (?,?,?,?)',[(version,'scene',key,u) for u in units])
                for n in members:
                    self.db.execute('INSERT OR IGNORE INTO links VALUES (?,?,?,?,?,?)',(version,'scene',key,'event',n['id'],'existing_group_member'))
                    self.db.execute('INSERT OR IGNORE INTO links VALUES (?,?,?,?,?,?)',(version,'event',n['id'],'scene',key,'existing_group_membership'))
                if g['anchor']:
                    self.db.execute('INSERT OR IGNORE INTO links VALUES (?,?,?,?,?,?)',(version,'environment',g['anchor'],'scene',key,'existing_stage_group'))
                prev='scene:'+str(phase.get('previous'))
                if prev in groups:
                    self.db.execute('INSERT OR IGNORE INTO links VALUES (?,?,?,?,?,?)',(version,'scene',prev,'scene',key,'inherited_previous:'+phase.get('relation_to_previous','unknown')))
            self.db.execute('INSERT INTO process_builds VALUES (?,?)',(version,1))

    def process_progress(self,version):
        """All unplaced/unknown pieces survive; no globally latest chapter number."""
        rows=self.browse(version,'scene');known={r['id'] for r in rows}
        successors={}
        for r in rows:
            p=r['payload'];previous='scene:'+str(p['previous'])
            if previous in known and p['relation_to_previous']=='after':
                successors.setdefault(previous,[]).append(r['id'])
        return dict(ends=[r['id'] for r in rows if r['id'] not in successors],
            unresolved=[r['id'] for r in rows if r['payload']['placement']=='unknown' or r['payload']['relation_to_previous']=='unknown'],
            basis='inherited_stage_constraints',establishes_relations=False)
