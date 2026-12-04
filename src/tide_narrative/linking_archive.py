"""Local two-pass archive -> on-demand stage-three reading, without model calls."""
from copy import deepcopy

class LinkingArchive:
    def __init__(self, bundles):
        self.scopes = {}
        self.units = {}
        self.scenes = {}
        for chapter, bundle in bundles.items():
            source = bundle['source']
            temporal = {s['id']: s for s in bundle['scene_material']['scenes']}
            for unit in source['units']:
                key = chapter + '/' + unit['id']
                self.units[key] = deepcopy(unit)
            for scene in bundle['scoped_material']['scenes']:
                context = temporal[scene['id']]
                self.scenes[chapter + '/' + scene['id']] = deepcopy(context)
                for scope in scene['scopes']:
                    key = chapter + '/' + scope['id']
                    if key in self.scopes:
                        raise ValueError('duplicate material')
                    self.scopes[key] = dict(chapter=chapter, scene=scene['id'], value=deepcopy(scope))

    def read_materials(self, keys):
        """Explicit selected materials only; archive metadata stays local."""
        result = []
        for key in dict.fromkeys(keys):
            row = self.scopes[key]; scope = row['value']
            scene = self.scenes[row['chapter'] + '/' + row['scene']]
            result.append(dict(id=key, actor=scope['actor'], content=scope['content'],
                forms=deepcopy(scope['forms']), about_time=deepcopy(scope['about_time']),
                scene=scene['account'],
                time_notes=[{k:v for k,v in n.items() if k in ('account','placement','relation_to_scene')} for n in scene['time_notes']],
                acquisition_status='not_supplied_by_this_archive'))
            if 'subjects' in scope:
                result[-1]['subjects']=deepcopy(scope['subjects'])
        return result

    def read_evidence(self, key):
        row = self.scopes[key]
        # Complete source units preserve speech/thought attribution. No semantic inference.
        ids = dict.fromkeys(r['source'] for r in row['value']['source_refs'])
        return [dict(id=row['chapter']+'/'+uid, text=self.units[row['chapter']+'/'+uid]['text']) for uid in ids]

    def source_refs(self, key):
        return deepcopy(self.scopes[key]['value']['source_refs'])

def make_linking_loop(archive, rankings, confirmed=(), semantic=None):
    """Use the existing bounded loop; provenance remains in its local proof registry."""
    from .bound_evidence_loop import BoundEvidenceLoop
    class ReadingLoop(BoundEvidenceLoop):
        def read(self, ids):
            rows=super().read(ids)
            for row in rows:
                row['sources']=[dict(proof_id=r['proof_id'],text=r['quote']) for r in row['sources']]
            return rows
    scopes={}
    for key in archive.scopes:
        row=archive.read_materials([key])[0]
        original=archive.scopes[key]['value']
        if 'acquisitions' in original:
            row['acquisitions']=deepcopy(original['acquisitions'])
            row['acquisition_status']='second_pass_proposal_not_name_knowledge'
        row['source_refs']=archive.source_refs(key)
        scopes[key]=row
    return ReadingLoop(scopes,rankings,confirmed,semantic=semantic)
