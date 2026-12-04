"""Bounded semantic investigation over source-backed material, not character memory."""
from copy import deepcopy
from .pipeline import digest


class EvidenceLoop:
    def __init__(self, scopes, rankings, confirmed=(), semantic=None, search_ids=None):
        self.scopes=deepcopy(scopes)
        self.rankings=deepcopy(rankings)
        self.confirmed=deepcopy(list(confirmed))
        self.seen=set();self.calls={}
        self.version=digest([scopes,rankings,self.confirmed])
        self.semantic=semantic
        self.search_ids=list(scopes) if search_ids is None else list(search_ids)

    def read(self, ids):
        if any(i not in self.scopes for i in ids):raise ValueError('unknown source id')
        self.seen.update(ids)
        return [deepcopy(self.scopes[i]) for i in dict.fromkeys(ids)]

    def tool(self, call):
        key=digest(call)
        if key in self.calls:return dict(reused=True,result=deepcopy(self.calls[key]))
        name=call['tool']
        if name=='read':
            sid=call['id'];radius=call.get('radius',2)
            if type(radius) is not int or not 0<=radius<=5:raise ValueError('context page radius')
            if sid not in self.scopes:raise ValueError('unknown scope')
            # Source order is context navigation only, not a temporal/causal edge.
            keys=list(self.scopes);i=keys.index(sid)
            result=dict(material=self.read(keys[max(0,i-radius):i+radius+1]),order='source_order_not_event_time')
        elif name=='search':
            q=call.get('query_id');offset=call.get('offset',0)
            if 'query' in call:
                query=call['query']
                if not isinstance(query,str) or not query.strip():raise ValueError('empty semantic query')
                q='dynamic-'+digest(query)
                if q not in self.rankings:
                    if self.semantic is None:raise ValueError('live semantic backend unavailable')
                    scores=self.semantic.search(query,{i:self.scopes[i]['content'] for i in self.search_ids})
                    if scores.status!='complete' or set(scores.scores)!=set(self.search_ids):raise ValueError('incomplete semantic retrieval')
                    self.rankings[q]=sorted([dict(id=i,score=s) for i,s in scores.scores.items()],key=lambda r:(-r['score'],r['id']))
            if q not in self.rankings or type(offset) is not int or offset<0:raise ValueError('search cursor')
            ranking=self.rankings[q];page=ranking[offset:offset+8]
            result=dict(candidates=page,material=self.read([r['id'] for r in page]),next_offset=offset+8 if offset+8<len(ranking) else None,total=len(ranking))
        elif name=='follow':
            sid=call['id']
            if sid not in self.scopes:raise ValueError('unknown scope')
            edges=[e for e in self.confirmed if sid in (e['earlier'],e['later'])]
            result=dict(edges=edges,material=self.read([i for e in edges for i in (e['earlier'],e['later'])]))
        else:raise ValueError('unknown evidence tool')
        returned={s['id'] for s in result.get('material',[])}
        result['available_links']=[dict(id=e['id'],earlier=e['earlier'],later=e['later'],authority='already_confirmed_do_not_rejudge') for e in self.confirmed if returned.intersection((e['earlier'],e['later']))]
        self.calls[key]=deepcopy(result)
        return dict(reused=False,result=result)

    def validate(self,data,tasks):
        if set(data)!={'calls','decisions'}:raise ValueError('loop response fields')
        if not isinstance(data['calls'],list) or not isinstance(data['decisions'],dict):raise ValueError('loop response type')
        if not set(data['decisions'])<=set(tasks):raise ValueError('unknown task')
        for row in data['decisions'].values():
            if row['status'] not in {'connected','rejected','unresolved'}:raise ValueError('decision status')
            if not row.get('reason'):raise ValueError('missing semantic reason')
            if row['status']!='unresolved' and not row['evidence']:raise ValueError('missing original evidence')
            for p in row['evidence']:
                if p['id'] not in self.seen or not p['quote'] or not any(p['quote'] in r['quote'] for r in self.scopes[p['id']]['source_refs']):raise ValueError('unread or altered source proof')
        return data
