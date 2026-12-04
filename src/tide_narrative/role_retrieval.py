"""Local retrieval views; ranking never establishes identity, time or knowledge."""
import re
from copy import deepcopy
from math import isfinite


def reading_context(metadata):
    role=metadata.get('role_source')
    if not role:
        return {}
    entry=role['entry']
    return dict(view_subject=dict(local_role=role['role'],surface=role['surface'],
        subject=deepcopy(role['subject'])),
        content_scope='system_record' if role['system_only'] else 'role_scoped_material',
        role_annotations={k:deepcopy(entry.get(k,[])) for k in
            ('modes','referents','name_knowledge','pending')})


def query_views(text,limit=24):
    # Punctuation produces search windows only, never new semantic events.
    parts=list(dict.fromkeys(s.strip() for s in re.split(r'[，。；！？\n]',text)
                            if len(s.strip())>=6))
    if len(parts)>limit:
        parts=[parts[round(i*(len(parts)-1)/(limit-1))] for i in range(limit)]
    return parts or [text]


def grams(text):
    text=re.sub(r'\W','',text)
    return {text[i:i+3] for i in range(max(0,len(text)-2))}


def rank(index,versions,target,semantic):
    rows=[dict(**r,version=v) for v in versions for r in index.browse(v,'event')]
    docs={str(n):r['body'] for n,r in enumerate(rows)}
    views=query_views(target['body'])
    def scores(query):
        result=semantic.search(query,docs)
        if result.status!='complete' or set(result.scores)!=set(docs):
            raise ValueError('incomplete role retrieval')
        if any(not isfinite(x) for x in result.scores.values()):
            raise ValueError('invalid retrieval score')
        return result.scores
    global_scores=scores(target['body'])
    local_scores=[scores(q) for q in views]
    qgrams=[grams(q) for q in views]
    role=target['payload'].get('role_source',{})
    output=[]
    for n,row in enumerate(rows):
        k=str(n);g=grams(row['body']);other=row['payload'].get('role_source',{})
        local=max(s[k] for s in local_scores)
        overlap=max((len(g&q)/len(q) if q else 0) for q in qgrams)
        fields=dict(same_surface=bool(role.get('surface')) and role.get('surface')==other.get('surface'),
                    same_scope=bool(role) and bool(other) and role.get('system_only')==other.get('system_only'))
        field_score=(int(fields['same_surface'])+int(fields['same_scope']))/2
        score=.25*global_scores[k]+.45*local+.25*overlap+.05*field_score
        output.append(dict(**row,score=score,ranking_evidence=dict(
            global_semantic=global_scores[k],local_semantic=local,
            local_text_overlap=overlap,fields=fields,field_score=field_score)))
    return dict(layer='event',versions=list(versions),items=sorted(output,key=lambda r:(-r['score'],r['version'],r['id'])),
        query_views=views,weights=dict(global_semantic=.25,local_semantic=.45,local_text_overlap=.25,fields=.05),
        establishes_relations=False,scope_matching_is_not_identity=True)
