"""Read-only local reference views; identity joins never rewrite acquired text."""
from copy import deepcopy


def build(result):
    a=result['archive']
    refs={r['id']:r for r in a.get('contextual_references',[])}
    entities={e['id'] for e in a.get('entities',[])}
    parent={k:k for k in set(refs)|entities}
    def find(k):
        while parent[k]!=k:k=parent[k]
        return k
    from .nearby_references import active_context_bindings
    valid=[b for b in active_context_bindings(a) if b.get('evidence')]
    joins=[];pending=[]
    for rid,ref in refs.items():
        matches=[b for b in valid if b['scope']==ref['scope'] and ref['surface'] in b['aliases']]
        choices={tuple(sorted(b['members'])) for b in matches}
        if len(choices)!=1:continue
        members=next(iter(choices))
        if len(members)!=1 or any(b.get('relation_kind')=='group_members' for b in matches):
            pending.append(dict(reference=rid,members=list(members),kind='membership_not_equality'));continue
        target=members[0]
        if target not in parent:continue
        left,right=find(rid),find(target)
        if left!=right:parent[max(left,right)]=min(left,right)
        joins.extend(b['id'] for b in matches)
    groups={}
    for rid in refs:
        root=find(rid)
        g=groups.setdefault(root,dict(id=root,references=[],registered_entities=[],deliveries=[],
            authority='local_reference_candidate_not_complete_character'))
        g['references'].append(deepcopy(refs[rid]))
    for eid in sorted(entities):
        root=find(eid)
        if root in groups:groups[root]['registered_entities'].append(eid)
    for d in result['deliveries']:
        if d['entity'] in parent and find(d['entity']) in groups:
            groups[find(d['entity'])]['deliveries'].append(deepcopy(d))
    return dict(schema='local-reference-materials-v1',groups=list(groups.values()),
                confirmed_connections=list(dict.fromkeys(joins)),memberships=pending,
                order='source output order; explicit time_context retained',
                rewrites_personal_text=False)
