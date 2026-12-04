"""OpenAI-compatible loopback embedding adapter; no PetLab imports."""
import json
from urllib.request import Request, urlopen
from urllib.parse import urlparse


class LocalHttpEncoder:
    def __init__(self, endpoint, *, batch_size=8, timeout=90):
        parsed=urlparse(endpoint)
        if parsed.scheme!='http' or parsed.hostname not in {'127.0.0.1','localhost','::1'}:
            raise ValueError('local embedding endpoint required')
        if batch_size<1:raise ValueError('batch size')
        self.endpoint,self.batch_size,self.timeout=endpoint,batch_size,timeout
        self.requests=0

    def encode(self,texts):
        vectors=[]
        for start in range(0,len(texts),self.batch_size):
            batch=texts[start:start+self.batch_size]
            request=Request(self.endpoint,data=json.dumps({'input':batch},ensure_ascii=False).encode('utf-8'),headers={'Content-Type':'application/json'})
            with urlopen(request,timeout=self.timeout) as response:data=json.load(response)
            self.requests+=1
            rows=data['data']
            if len(rows)!=len(batch) or sorted(r['index'] for r in rows)!=list(range(len(batch))):
                raise ValueError('embedding response indices')
            vectors.extend(r['embedding'] for r in sorted(rows,key=lambda r:r['index']))
        return vectors
