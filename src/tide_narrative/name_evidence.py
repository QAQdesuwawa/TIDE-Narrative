"""Deterministic reuse of attributed speech and acquisition, never re-parse names."""
from copy import deepcopy
from .pipeline import digest
from .identity_presentation import precedes


def bind_speech(attributed, acquisition):
    scopes={s['id']:s for e in acquisition['shared_scenes'] for s in e['scopes']}
    bound=[];pending=[]
    for record in attributed['records']:
        if record['kind']!='speech':continue
        text=record['content']
        if not text:raise ValueError('empty attributed speech')
        # Exact existing text + already bound speaker. Different chapter-local
        # unit IDs are not reused as identities across extraction versions.
        hits=[]
        for sid,s in scopes.items():
            if record['subject']!=s['actor'] or 'speech' not in s['forms']:continue
            for ref in s['source_refs']:
                offsets=[i for i in range(len(ref['quote'])) if ref['quote'].startswith(text,i)]
                for offset in offsets:
                    hits.append((sid,ref['source'],ref['start']+offset,ref['start']+offset+len(text)))
        hits=list(dict.fromkeys(hits))
        if len(hits)!=1:
            pending.append(dict(record=record['id'],reason='speech_source_absent' if not hits else 'speech_source_ambiguous'))
            continue
        sid,source,start,end=hits[0]
        row=dict(id='speech-'+digest([digest(attributed),record['id'],hits[0]])[:24],
                 record=record['id'],scope=sid,speaker=record['subject'],text=text,
                 source=source,start=start,end=end,name_uses=deepcopy(record['name_uses']))
        if any(not n['label'] or n['label'] not in text for n in row['name_uses']):raise ValueError('name use outside attributed speech')
        bound.append(row)
    return dict(schema='bound-name-evidence-v1',speech=bound,pending=pending,
                attributed_hash=digest(attributed),acquisition_hash=digest(acquisition))


def delivery_speech(binding,acquisition):
    if binding['acquisition_hash']!=digest(acquisition):raise ValueError('changed acquisition')
    projections={p['id']:p for p in acquisition['projections']}
    result=[]
    for edge in acquisition['acquisition_edges']:
        if edge['mode'] not in {'heard','self'}:continue
        projection=projections[edge['projection']]
        for speech in binding['speech']:
            if speech['scope']!=projection['scope']:continue
            if edge['mode']=='self' and edge['recipient']!=speech['speaker']:continue
            visible=projection['selection']=='full' or any(
                e['source_ref']['source']==speech['source'] and
                e['source_ref']['start']<=speech['start'] and speech['end']<=e['source_ref']['end']
                for e in projection['excerpts'])
            if visible:
                result.append(dict(observer=edge['recipient'],projection=projection['id'],mode=edge['mode'],**deepcopy(speech)))
    return result


def name_observations(binding,acquisition):
    observations={}
    for speech in delivery_speech(binding,acquisition):
        for use in speech['name_uses']:
            identity=digest([speech['observer'],speech['id'],use])
            observations[identity]=dict(id=identity,observer=speech['observer'],at=speech['scope'],
                speaker=speech['speaker'],entity=use['entity'],label=use['label'],use=use['use'],
                speech=speech['id'],mode=speech['mode'],status='observed_name_use_not_identity_equivalence')
    return list(observations.values())


def available(observations,observer,at,before=()):
    # Later recognition never rewrites a historical checkpoint; unrelated
    # names are not concatenated, and observing a use is not adopting a belief.
    return [deepcopy(o) for o in observations if o['observer']==observer and precedes(before,o['at'],at)]


def check_name_evidence(binding,acquisition,observer,scope,label,evidence):
    """A proof must lie inside actually acquired attributed speech.

    This gate does not decide whom a label denotes or whether a statement is
    true. Those are retained semantic bindings; never inferred from a string.
    """
    if not evidence:return dict(eligible=False,reason='missing_evidence')
    allowed=[s for s in delivery_speech(binding,acquisition) if s['observer']==observer and s['scope']==scope]
    for proof in evidence:
        if proof['scope']!=scope or not proof['quote'] or not any(proof['quote'] in s['text'] for s in allowed):
            return dict(eligible=False,reason='outside_acquired_speech_content')
    if not any(label in p['quote'] for p in evidence):return dict(eligible=False,reason='label_not_in_evidence')
    return dict(eligible=True,reason='acquired_speech_only_identity_judgment_separate')
