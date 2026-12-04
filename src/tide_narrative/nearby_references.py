"""Source-scoped reference retention; explicit local identity updates only.

A contextual recipient is not a guessed individual or a guessed group roster.
"""
from copy import deepcopy
import hashlib
import json


def stable(kind, value):
    return kind+':'+hashlib.sha256(json.dumps(value,ensure_ascii=False,sort_keys=True).encode()).hexdigest()[:24]


def scope_for(archive, refs):
    units=sorted({r['source'] for r in refs})
    if not units:return None
    phases=sorted(p['id'] for s in archive.get('scenes',[]) for p in s.get('phases',[]) if set(units)&set(p['units']))
    scenes=sorted(s['id'] for s in archive.get('scenes',[]) if set(units)&set(s['units']))
    return dict(scenes=scenes,phases=phases,units=[] if phases else units)


def add_context_binding(archive, *, aliases, members, scope, evidence, status, supersedes=None, relation_kind=None):
    """Persist an upstream-confirmed local equivalence without a model call.

    Resolving the reference changes system identity only, not what a recipient
    knows, and never rewrites the narrative or its name presentation.
    """
    if status not in {'accepted','confirmed'}:raise ValueError('identity update must already be confirmed')
    known={e['id'] for e in archive['entities']} | {r['id'] for r in archive.get('contextual_references',[])}
    if not aliases or not members or not set(members)<=known or not scope or not evidence:
        raise ValueError('local binding requires aliases, scope, existing members and evidence')
    texts={u['id']:u['text'] for u in archive['units']}
    for r in evidence:
        source=texts.get(r.get('source'))
        if source is None or not 0<=r['start']<r['end']<=len(source) or source[r['start']:r['end']]!=r['quote']:
            raise ValueError('identity evidence does not match source')
    old=archive.get('context_bindings',[])
    if supersedes and not any(x['id']==supersedes for x in old):raise ValueError('unknown prior binding')
    record=dict(aliases=list(dict.fromkeys(aliases)),members=list(dict.fromkeys(members)),scope=deepcopy(scope),
                evidence=deepcopy(evidence),status=status,supersedes=supersedes)
    if relation_kind is not None:
        if relation_kind not in {'same_entity','group_members'}:raise ValueError('unknown identity relation kind')
        if relation_kind=='same_entity' and len(record['members'])!=1:raise ValueError('same entity requires one target')
        record['relation_kind']=relation_kind
    record['id']=stable('local-binding',record)
    result=deepcopy(archive)
    result.setdefault('context_bindings',[])
    if record not in result['context_bindings']:result['context_bindings'].append(record)
    return result


def active_context_bindings(archive):
    rejected={r['binding'] for r in archive.get('context_binding_reviews',[]) if r['status']=='rejected'}
    eligible=[b for b in archive.get('context_bindings',[]) if b.get('status') in {'accepted','confirmed'} and b['id'] not in rejected]
    replaced={b.get('supersedes') for b in eligible}
    return [b for b in eligible if b['id'] not in replaced]


def resolve_context_chain(reference, records, bindings):
    """Traverse confirmed links only; local terminal references stay local.

    Multiple members fan out, never become identity equations. Cycles use a
    deterministic local representative and do not create a registered person.
    """
    used=[]
    def walk(uid,path):
        if uid in path:return [min(path[path.index(uid):])],False
        record=records.get(uid)
        if record is None:return [uid],False
        matches=[b for b in bindings if b['scope']==record['scope'] and record['surface'] in b['aliases']]
        choices={tuple(sorted(b['members'])) for b in matches}
        if len(choices)>1:return [],True
        if not choices:return [uid],False
        used.extend(b['id'] for b in matches)
        targets=[]
        for target in next(iter(choices)):
            found,conflict=walk(target,path+[uid])
            if conflict:return [],True
            targets.extend(found)
        return list(dict.fromkeys(targets)),False
    members,conflict=walk(reference,[])
    return members,conflict,list(dict.fromkeys(used))


class NearbyReferences:
    def __init__(self,archive):
        self.archive=archive
        self.records={x['id']:deepcopy(x) for x in archive.get('contextual_references',[])}
        self.receipts=[]

    def resolve(self,surface,refs,line):
        scope=scope_for(self.archive,refs)
        if not scope:return None
        scoped_units={u for s in self.archive.get('scenes',[]) for p in s.get('phases',[]) if p['id'] in scope['phases'] for u in p['units']} or set(scope['units'])
        anchor=next((u for u in self.archive['units'] if u['id'] in scoped_units),None)
        uid=stable('context-ref',[(anchor['id'],anchor['text']) if anchor else None,scope,surface])
        record=self.records.setdefault(uid,dict(id=uid,surface=surface,scope=scope,kind='contextual_recipient',
                                              members=[],binding_status='unestablished',occurrences=[]))
        occurrence=dict(line=line,source_refs=deepcopy(refs))
        if occurrence not in record['occurrences']:record['occurrences'].append(occurrence)
        bindings=active_context_bindings(self.archive)
        members,conflict,used=resolve_context_chain(uid,self.records,bindings)
        if conflict or not used:members=[]
        record['members']=members
        record['binding_status']='bound' if members else ('ambiguous' if conflict else 'unestablished')
        record['binding_ids']=used
        self.receipts.append(dict(reference=uid,surface=surface,scope=scope,members=members,
                                 status=record['binding_status'],binding_ids=record['binding_ids'],line=line))
        return dict(reference=uid,entities=members or [uid],status=record['binding_status'])

    def finish(self):
        self.archive['contextual_references']=list(self.records.values())
        return self.receipts


def reject_context_bindings(result, binding_ids, *, reason):
    """Record an explicit local rejection; keep original proposal and proof history."""
    if not reason or not binding_ids:raise ValueError('rejection needs binding IDs and reason')
    archive=deepcopy(result['archive'])
    known={b['id'] for b in archive.get('context_bindings',[])}
    if not set(binding_ids)<=known:raise ValueError('unknown binding to reject')
    reviews=archive.setdefault('context_binding_reviews',[])
    for bid in binding_ids:
        record=dict(binding=bid,status='rejected',reason=reason)
        if record not in reviews:reviews.append(record)
    from .semantic_materials_r74 import accept
    updated=accept(archive,result['raw_output'])
    updated['stage_three_binding_receipts']=deepcopy(result.get('stage_three_binding_receipts',[]))
    return updated
