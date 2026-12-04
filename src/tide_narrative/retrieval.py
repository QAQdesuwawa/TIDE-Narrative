"""Independent evidence retrieval ports; retrieval never establishes knowledge or edges."""
from dataclasses import dataclass
from copy import deepcopy
from math import isfinite, sqrt
from typing import Protocol, Mapping


@dataclass(frozen=True)
class SemanticResult:
    scores: Mapping[str, float]
    status: str = 'complete'


class SemanticSearch(Protocol):
    def search(self, query: str, documents: Mapping[str, str]) -> SemanticResult: ...


class Encoder(Protocol):
    def encode(self, texts: list[str]) -> list[list[float]]: ...


class VectorSearch:
    """Inject a real encoder; cache exact texts for this backend instance."""
    def __init__(self, encoder: Encoder):
        self.encoder, self.cache = encoder, {}

    def search(self, query, documents):
        missing = list(dict.fromkeys(t for t in [query, *documents.values()] if t not in self.cache))
        if missing:
            vectors = self.encoder.encode(missing)
            if len(vectors) != len(missing):
                raise ValueError('encoder coverage')
            for vector in vectors:
                if not vector or any(not isfinite(x) for x in vector) or not any(vector):
                    raise ValueError('invalid embedding')
            self.cache.update(zip(missing, (tuple(v) for v in vectors)))
        q = self.cache[query]
        scores = {}
        for key, text in documents.items():
            v = self.cache[text]
            if len(q) != len(v):
                raise ValueError('embedding dimensions')
            scores[key] = max(-1., min(1., sum(a*b for a,b in zip(q,v)) /
                                       sqrt(sum(a*a for a in q)*sum(b*b for b in v))))
        return SemanticResult(scores)


class EvidenceRetriever:
    """Repository + strategy injection. IDs are globally namespaced by extraction.

    chapter is an available-corpus horizon, never an event-time assertion.
    Character mode requires caller-reviewed projections and knowledge checkpoints.
    No system text, source quotes or hidden edges enter that search or its cards.
    """
    def __init__(self, semantic: SemanticSearch | None = None):
        self.semantic = semantic
        self.scopes, self.experiences, self.edges, self.grants = {}, {}, {}, {}

    @staticmethod
    def key(extraction, local):
        # Length-prefix avoids ambiguous namespace concatenation.
        return f'{len(extraction)}:{extraction}{local}'

    def add_bundle(self, extraction, chapter, bundle):
        if not extraction or type(chapter) is not int or chapter < 0:
            raise ValueError('extraction identity/horizon')
        metadata = {s['id']: s for s in bundle['scene_material']['scenes']}
        scopes, experiences = {}, {}
        for scene in bundle['scoped_material']['scenes']:
            eid = self.key(extraction, scene['id'])
            ids = []
            for scope in scene['scopes']:
                sid = self.key(extraction, scope['id'])
                if sid in scopes:
                    raise ValueError('duplicate scope')
                ids.append(sid)
                scopes[sid] = dict(id=sid, experience=eid, chapter=chapter,
                                   original=deepcopy(scope))
            experiences[eid] = dict(id=eid, chapter=chapter, scopes=ids,
                                    context=deepcopy(metadata[scene['id']]))
        for key, value in scopes.items():
            if key in self.scopes and self.scopes[key] != value:
                raise ValueError('immutable extraction changed; use a new version')
        for key, value in experiences.items():
            if key in self.experiences and self.experiences[key] != value:
                raise ValueError('immutable experience changed')
        self.scopes.update(scopes)
        self.experiences.update(experiences)

    def add_edge(self, *, id, source, target, relation, evidence, established_at, review):
        if review != 'accepted' or source not in self.scopes or target not in self.scopes or source == target or not relation or not evidence:
            raise ValueError('edge requires reviewed endpoints and evidence')
        if type(established_at) is not int or established_at < max(self.scopes[source]['chapter'], self.scopes[target]['chapter']):
            raise ValueError('edge established horizon')
        row = dict(id=id, source=source, target=target, relation=relation,
                   evidence=deepcopy(evidence), established_at=established_at)
        if id in self.edges and self.edges[id] != row:
            raise ValueError('immutable edge changed')
        self.edges[id] = row

    def add_projection(self, *, id, scope, character, content, modes, known_at, review):
        # This is a trusted semantic-review port, NOT automatic acquisition inference.
        if review != 'accepted' or scope not in self.scopes or not character or not content or not modes:
            raise ValueError('projection requires reviewed acquisition')
        if type(known_at) is not int or known_at < 0:
            raise ValueError('knowledge checkpoint')
        row = dict(id=id, scope=scope, character=character, content=content,
                   modes=list(modes), known_at=known_at)
        if id in self.grants and self.grants[id] != row:
            raise ValueError('immutable projection changed')
        self.grants[id] = deepcopy(row)

    def retrieve(self, query, *, horizon, seeds=(), hops=1, character=None, known_at=None):
        if type(horizon) is not int or horizon < 0 or type(hops) is not int or hops < 0:
            raise ValueError('retrieval bounds')
        if character is not None and (type(known_at) is not int or known_at < 0):
            raise ValueError('character needs knowledge checkpoint')
        available = {k:v for k,v in self.scopes.items() if v['chapter'] <= horizon}
        projections = {}
        if character is not None:
            for p in self.grants.values():
                if p['character'] == character and p['known_at'] <= known_at and p['scope'] in available:
                    projections.setdefault(p['scope'], []).append(p)
            available = {k:v for k,v in available.items() if k in projections}
        documents = {k: '\n'.join(p['content'] for p in projections[k]) if character is not None
                     else v['original']['content'] for k,v in available.items()}
        if any(s not in available for s in seeds):
            raise ValueError('seed unavailable in this view')
        result = self.semantic.search(query, documents) if self.semantic and documents else SemanticResult({}, 'unavailable')
        if result.status not in {'complete','partial','timeout','unavailable'} or not set(result.scores) <= set(available):
            raise ValueError('semantic response scope/status')
        if any(not isfinite(s) for s in result.scores.values()):
            raise ValueError('invalid semantic score')
        reasons = {k:[dict(route='semantic', score=s)] for k,s in result.scores.items()}
        for seed in seeds:
            reasons.setdefault(seed, []).append(dict(route='exact'))
        frontier, visited, used = set(reasons), set(reasons), {}
        # Character relations require a separate knowledge contract; do not expose system edges.
        if character is None:
            for _ in range(hops):
                following = set()
                for eid, edge in self.edges.items():
                    a,b = edge['source'],edge['target']
                    if edge['established_at'] > horizon or a not in available or b not in available:
                        continue
                    if a in frontier or b in frontier:
                        used[eid] = edge
                        for target, origin in ((a,b),(b,a)):
                            if origin in frontier:
                                reasons.setdefault(target, []).append(dict(route='edge', edge=eid, via=origin))
                                if target not in visited: following.add(target)
                visited.update(following)
                frontier = following
                if not frontier: break
        groups = {}
        for sid in reasons:
            groups.setdefault(available[sid]['experience'], []).append(sid)
        def score(ids):
            return max((result.scores[s] for s in ids if s in result.scores), default=float('-inf'))
        cards = []
        for eid, matches in sorted(groups.items(), key=lambda item:(-score(item[1]), item[0])):
            exp = self.experiences[eid]
            if character is None:
                contents = [dict(id=s, **deepcopy({k:v for k,v in self.scopes[s]['original'].items() if k!='id'})) for s in exp['scopes']]
                context = deepcopy(exp['context'])
            else:
                contents = [dict(id=s, projections=deepcopy(projections[s])) for s in exp['scopes'] if s in projections]
                context = None
            cards.append(dict(experience=eid, matched=matches, contents=contents, context=context))
        return dict(schema='narrative-retrieval-v1', view='system' if character is None else 'character',
                    cards=cards, reasons=reasons, edges=deepcopy(list(used.values())),
                    semantic_status=result.status,
                    unexamined=[k for k in available if k not in result.scores],
                    establishes_relations=False)
