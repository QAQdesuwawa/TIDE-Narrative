"""Reuse established identity views along explicitly confirmed event links."""
from copy import deepcopy
from .identity_presentation import IdentityViews,precedes


class ChainedIdentityViews(IdentityViews):
    def __init__(self,scopes,before=()):
        super().__init__(scopes,before)
        self.links={}
        self.revisions={}

    def add_link(self,*,id,earlier,later,status,evidence):
        # Retrieval/model proposals are not established links. No title match,
        # adjacency, shared speaker or system entity establishes a connection.
        if status!='confirmed':raise ValueError('event link not confirmed')
        if earlier==later or earlier not in self.scopes or later not in self.scopes:
            raise ValueError('event link endpoints')
        if not precedes(self.before,earlier,later):raise ValueError('event order not established')
        refs=self.proof(evidence)
        if any(not precedes(self.before,r['scope'],later) for r in refs):raise ValueError('future link evidence')
        self.put(self.links,id,dict(id=id,earlier=earlier,later=later,evidence=refs))

    def path(self,earlier,later):
        todo=[(earlier,[])];seen=set()
        while todo:
            node,path=todo.pop(0)
            if node==later:return path
            if node in seen:continue
            seen.add(node)
            todo.extend((v['later'],path+[v['id']]) for v in self.links.values() if v['earlier']==node)
        return None

    def revise(self,*,id,observer,old,new,at,evidence):
        if old==new or any(n not in self.names for n in (old,new)):raise ValueError('revision names')
        a,b=self.names[old],self.names[new]
        if not self.same_for(observer,a['view'],b['view'],at):raise ValueError('revision identity not established')
        if any(not precedes(self.before,n['at'],at) for n in (a,b)):raise ValueError('future revision name')
        refs=self.proof(evidence)
        if at not in self.scopes or any(not precedes(self.before,r['scope'],at) for r in refs):raise ValueError('future revision evidence')
        if precedes([(r['old'],r['new']) for r in self.revisions.values()],new,old):raise ValueError('cyclic revision')
        self.put(self.revisions,id,dict(id=id,observer=observer,old=old,new=new,at=at,evidence=refs))

    def reusable(self,observer,at,view):
        result=[]
        for name,n in self.names.items():
            try:label=super().resolve(observer,at,view,name)
            except ValueError:continue
            path=self.path(n['at'],at)
            if path is None:continue
            result.append(dict(name=name,label=label,path=path,evidence=deepcopy(n['evidence'])))
        # A new alias alone is not a correction. Explicit revisions take effect
        # only after their event and within this observer's connected history.
        ids={r['name'] for r in result}
        replaced={r['old'] for r in self.revisions.values() if r['observer']==observer and r['new'] in ids
                  and precedes(self.before,r['at'],at) and self.path(r['at'],at) is not None}
        return [r for r in result if r['name'] not in replaced]

    def choose_name(self,observer,at,view):
        rows=self.reusable(observer,at,view)
        if not rows:raise ValueError('no established chain name')
        if len({r['label'] for r in rows})!=1:raise ValueError('multiple established names need context selection')
        return rows[0]['name']

    def resolve(self,observer,at,view,name):
        if name not in {r['name'] for r in self.reusable(observer,at,view)}:
            raise ValueError('name not reusable along established chain')
        return super().resolve(observer,at,view,name)
