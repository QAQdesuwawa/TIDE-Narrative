"""Explicit evidence-backed perspective projection; no identity-to-knowledge inference."""
from copy import deepcopy
from .pipeline import digest


def fragment(records, material, field, start, end):
    r=records[material]
    text=r['content'] if field=='content' else r['evidence'][int(field.split(':')[1])]['原文']
    if not 0<=start<end<=len(text):raise ValueError('source range')
    return dict(material=material,field=field,start=start,end=end,text=text[start:end],version=digest(r))


def validate_fragment(f,records):
    if fragment(records,f['material'],f['field'],f['start'],f['end'])!=f:raise ValueError('stale source')


def project(records,knowledge,actor,clock,at):
    """Only already-reviewed acquisition records authorize delivery, not co-presence."""
    objects={};cards=[];unknown=[]
    for row in knowledge:
        if row['actor']!=actor:continue
        if row['clock']!=clock:
            unknown.append(dict(receipt=row['id'],reason='incomparable_time'));continue
        if row['at']>at:continue
        if row.get('review')!='accepted':
            unknown.append(dict(receipt=row['id'],reason='unreviewed'));continue
        try:
            for f in row['proof']+row['delivered']:validate_fragment(f,records)
        except (ValueError,KeyError):
            unknown.append(dict(receipt=row['id'],reason='stale_evidence'));continue
        if row['status']!='known':
            unknown.append(dict(receipt=row['id'],reason=row['status']));continue
        # A global identity join does not prove the actor recognizes two aliases.
        key=(row['object'],row.get('perspective_ref') or row['id'])
        # Per-view opaque name: no global name/aliases or whole source record.
        if key not in objects:objects[key]=dict(ref='entity-'+str(len(objects)+1),known_names=[])
        obj=objects[key]
        for name in row['names']:
            if name not in obj['known_names']:obj['known_names'].append(name)
        cards.append(dict(receipt=row['id'],entity=obj['ref'],acquired_at=row['at'],
            acquisition=row['acquisition'],speech_roles=row.get('speech_roles'),fragments=[dict(material=f['material'],field=f['field'],
            start=f['start'],end=f['end'],text=f['text']) for f in row['delivered']],
            disclosure='not_decided_by_knowledge'))
    return dict(actor=actor,clock=clock,at=at,objects=list(objects.values()),cards=cards,
                unresolved=unknown,absence_means='no_evidence_in_this_projection_not_proven_ignorance')


def receipt(records,actor,object_id,clock,at,names,delivered,proof,acquisition,reviewer,status='known',perspective_ref=None):
    if status not in {'known','unknown','explicitly_unaware'} or not proof or not reviewer:raise ValueError('knowledge evidence')
    for f in proof+delivered:validate_fragment(f,records)
    if any(not isinstance(n,str) or not n or not any(n in f['text'] for f in delivered) for n in names):raise ValueError('name not in delivered source')
    value=dict(actor=actor,object=object_id,clock=clock,at=at,names=deepcopy(names),
        delivered=deepcopy(delivered),proof=deepcopy(proof),acquisition=acquisition,
        reviewer=reviewer,review='accepted',status=status,perspective_ref=perspective_ref)
    return dict(value,id='knowledge-'+digest(value)[:24])
