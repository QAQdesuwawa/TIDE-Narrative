"""Independent local cross-encoder port. Scores are evidence relevance, not facts."""
import json, math
from urllib.request import Request, urlopen
from urllib.parse import urlparse


class LocalReranker:
    def __init__(self, endpoint, timeout=120):
        if urlparse(endpoint).hostname not in {'127.0.0.1','localhost','::1'} or urlparse(endpoint).scheme!='http':
            raise ValueError('loopback reranker required')
        self.endpoint,self.timeout=endpoint,timeout

    def rank(self, query, documents):
        keys=list(documents)
        if not keys:return {}
        req=Request(self.endpoint,data=json.dumps(dict(query=query,documents=list(documents.values())),ensure_ascii=False).encode(),headers={'Content-Type':'application/json'})
        with urlopen(req,timeout=self.timeout) as response:data=json.load(response)
        rows=data.get('results',data.get('data',[]))
        if len(rows)!=len(keys) or sorted(r['index'] for r in rows)!=list(range(len(keys))):
            raise ValueError('reranker coverage')
        scores={keys[r['index']]:r.get('relevance_score',r.get('score')) for r in rows}
        if any(type(v) not in (int,float) or not math.isfinite(v) or not 0<=v<=1 for v in scores.values()):
            raise ValueError('reranker scores')
        return scores
