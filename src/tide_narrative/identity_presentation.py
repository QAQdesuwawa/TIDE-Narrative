"""Evidence-bound identity viewpoints over acquisition projections.

System identity is never the key of a character's alias table. Semantic
bindings are supplied by a reviewer/model; local code only locates and renders.
"""
from copy import deepcopy
from .pipeline import digest


def precedes(edges, earlier, later):
    if earlier==later:return True
    graph={}
    for a,b in edges:graph.setdefault(a,set()).add(b)
    todo=[earlier];seen=set()
    while todo:
        a=todo.pop()
        if a==later:return True
        if a in seen:continue
        seen.add(a);todo.extend(graph.get(a,()))
    return False


class IdentityViews:
    def __init__(self, scopes, before=()):
        self.scopes=deepcopy(scopes)
        self.before=[];self.views={};self.names={};self.revelations={}
        for a,b in before:
            if a not in scopes or b not in scopes or precedes(self.before,b,a):
                raise ValueError('invalid/cyclic established time order')
            self.before.append((a,b))

    def proof(self, evidence):
        if not evidence:raise ValueError('missing naming evidence')
        refs=[]
        for e in evidence:
            if set(e)!={'scope','quote'} or e['scope'] not in self.scopes or not e['quote']:
                raise ValueError('naming evidence source')
            found=[r for r in self.scopes[e['scope']]['source_refs'] if e['quote'] in r['quote']]
            if not found:raise ValueError('naming evidence not in source')
            refs.append(deepcopy(e))
        return refs

    @staticmethod
    def put(table, key, value):
        if key in table and table[key]!=value:raise ValueError('immutable identity record changed')
        table[key]=deepcopy(value)

    def add_view(self, *, id, observer, entity, anchor, evidence):
        if not id or not observer or not entity or anchor not in self.scopes:raise ValueError('identity view')
        self.put(self.views,id,dict(id=id,observer=observer,entity=entity,anchor=anchor,evidence=self.proof(evidence)))

    def add_name(self, *, id, view, at, label, speaker, mode, evidence):
        if view not in self.views or at not in self.scopes or not label or mode not in {'heard','seen','read','self','context'}:
            raise ValueError('name observation')
        refs=self.proof(evidence)
        if not any(label in e['quote'] for e in refs):raise ValueError('label absent from evidence')
        if any(not precedes(self.before,e['scope'],at) for e in refs):raise ValueError('name evidence not yet available')
        self.put(self.names,id,dict(id=id,view=view,at=at,label=label,speaker=speaker,mode=mode,evidence=refs))

    def add_reference_label(self, *, id, view, at, label, evidence):
        """Source-supported model reference, NOT an observation of a name."""
        if view not in self.views or at not in self.scopes or not label:
            raise ValueError('reference label binding')
        refs=self.proof(evidence)
        if any(not precedes(self.before,e['scope'],at) for e in refs):
            raise ValueError('reference evidence not yet available')
        self.put(self.names,id,dict(id=id,view=view,at=at,label=label,evidence=refs,
                                  mode='reference',authority='model_reference_not_name_acquisition'))

    def add_revelation(self, *, id, observer, left, right, at, evidence):
        if left==right or at not in self.scopes or any(v not in self.views or self.views[v]['observer']!=observer for v in (left,right)):
            raise ValueError('identity revelation viewpoint')
        self.put(self.revelations,id,dict(id=id,observer=observer,left=left,right=right,at=at,evidence=self.proof(evidence)))

    def same_for(self,observer,left,right,at):
        if any(v not in self.views or self.views[v]['observer']!=observer or not precedes(self.before,self.views[v]['anchor'],at) for v in (left,right)):
            return False
        graph={}
        for r in self.revelations.values():
            if r['observer']==observer and precedes(self.before,r['at'],at):
                graph.setdefault(r['left'],set()).add(r['right']);graph.setdefault(r['right'],set()).add(r['left'])
        todo=[left];seen=set()
        while todo:
            v=todo.pop()
            if v==right:return True
            if v in seen:continue
            seen.add(v);todo.extend(graph.get(v,()))
        return False

    def resolve(self,observer,at,view,name):
        if view not in self.views or self.views[view]['observer']!=observer or name not in self.names:
            raise ValueError('unbound character name')
        record=self.names[name]
        if not precedes(self.before,self.views[view]['anchor'],at) or not precedes(self.before,record['at'],at):
            raise ValueError('name not established at this event')
        if not self.same_for(observer,view,record['view'],at):
            raise ValueError('identity connection not known by this observer')
        return record['label']


def build_tasks(acquisition, entity_labels=()):
    scopes={s['id']:s for e in acquisition['shared_scenes'] for s in e['scopes']}
    projections={p['id']:p for p in acquisition['projections']}
    grouped={}
    for edge in acquisition['acquisition_edges']:
        grouped.setdefault((edge['recipient'],edge['projection']),set()).add(edge['mode'])
    tasks={}
    for (observer,pid),modes in sorted(grouped.items()):
        p=projections[pid]
        content=scopes[p['scope']]['content'] if p['selection']=='full' else '\n'.join(e['content'] for e in p['excerpts'])
        candidates=[]
        for entity in entity_labels:
            for label in dict.fromkeys([*entity.get('display_names',[]),'{{'+entity['id']+'}}']):
                if not label:continue
                offsets=[i for i in range(len(content)) if content.startswith(label,i)]
                for occurrence,offset in enumerate(offsets):
                    candidates.append(dict(text=label,occurrence=occurrence,start=offset,end=offset+len(label),system_entity_candidate=entity['id']))
        tasks['N'+digest([observer,pid,content])[:20]]=dict(observer=observer,projection=pid,at=p['scope'],
            content=content,modes=sorted(modes),content_hash=digest(content))
        if entity_labels:tasks['N'+digest([observer,pid,content])[:20]]['mention_candidates']=candidates
    return dict(schema='identity-presentation-tasks-v1',tasks=tasks,system_scopes=deepcopy(scopes),
                acquisition_hash=digest(acquisition))


def render_task(task, mentions, registry):
    """Replace only reviewed narrative mentions. Quoted words stay byte-exact.

    No global string replacement. The caller must establish mention coverage;
    an empty list is not an automatic approval of unreviewed text.
    """
    text=task['content'];ranges=[]
    for m in mentions:
        if m['role'] not in {'narrative','quote'} or not m['text'] or type(m['occurrence']) is not int or m['occurrence']<0:
            raise ValueError('mention shape')
        offsets=[i for i in range(len(text)) if text.startswith(m['text'],i)]
        if m['occurrence']>=len(offsets):raise ValueError('mention occurrence')
        lo=offsets[m['occurrence']];hi=lo+len(m['text'])
        if m['role']=='quote':replacement=m['text']
        else:
            name=m.get('name')
            if name is None and hasattr(registry,'choose_name'):
                name=registry.choose_name(task['observer'],task['at'],m['view'])
            replacement=registry.resolve(task['observer'],task['at'],m['view'],name)
        ranges.append((lo,hi,replacement))
    ranges.sort()
    if any(a[1]>b[0] for a,b in zip(ranges,ranges[1:])):raise ValueError('overlapping mention bindings')
    out=[];end=0
    for lo,hi,label in ranges:out.extend((text[end:lo],label));end=hi
    out.append(text[end:])
    return ''.join(out)


def assemble(acquisition, decisions, registry, entity_labels=()):
    packet=build_tasks(acquisition,entity_labels)
    if not set(decisions)<=set(packet['tasks']):raise ValueError('unknown presentation task')
    rendered={};pending=[]
    for tid,task in packet['tasks'].items():
        row=decisions.get(tid)
        if row is None or row.get('status')!='reviewed':
            pending.append(dict(task=tid,reason='mention_binding_unreviewed'));continue
        if row.get('content_hash')!=task['content_hash']:raise ValueError('stale mention decision')
        covered={(m['text'],m['occurrence']) for m in row['mentions']}
        if any((m['text'],m['occurrence']) not in covered for m in task.get('mention_candidates',[])):
            pending.append(dict(task=tid,reason='existing_system_mention_not_reviewed'));continue
        try:rendered[(task['observer'],task['projection'])]=render_task(task,row['mentions'],registry)
        except ValueError as exc:pending.append(dict(task=tid,reason=str(exc)))
    views={}
    for observer,scenes in acquisition['views'].items():
        views[observer]=[]
        for scene in scenes:
            items=[]
            for item in scene['items']:
                key=(observer,item['projection'])
                if key in rendered:items.append(dict(scope=item['scope'],modes=item['modes'],content=rendered[key]))
            views[observer].append(dict(scene=scene['scene'],items=items))
    return dict(schema='identity-presentation-v1',views=views,pending=pending,
                status='pending' if pending else 'candidate',acquisition_hash=packet['acquisition_hash'])


SYSTEM='''你是故事外的身份与称呼核对员。系统实体身份和角色获取范围已经确定，不重拆，不重判谁获得整段。tasks是本地绑定的个人获取正文，system_scopes仅供核对，不能直接交给角色。
本轮区分系统实体、某角色认作的身份切面、这次实际称呼。同实体的两个化名不自动表示角色知道是同一个人；不同人物使用同称呼也不自动合并。根据自我介绍、实际称呼、当场交互和身份揭露判断，不按姓名字符串猜。
返回JSON含views、names、revelations、decisions。views每项{id,observer,entity,anchor,evidence}，id为本轮切面键（已有切面复用），anchor为有依据接触该身份的范围ID，evidence为[{scope,quote}]原文连续依据。names每项{id,view,at,label,speaker,mode,evidence}，label是原文称呼，speaker是说该称呼的实体ID或null，mode=heard/seen/read/self；at表示在该范围已能确认该角色获知，不声称首次获知。称呼字面出现不等于全部听众知道，引用要支持获取。revelations每项{id,observer,left,right,at,evidence}仅表示该角色有依据认出两个切面为同一人，不是系统识别。没有揭露就空。
decisions按任务ID返回{status:reviewed/unresolved,content_hash:照抄任务指纹,mentions:[{text:正文中人物指称原词,occurrence:从0计第几处,role:narrative/quote,view:对应切面ID,name:对应称呼观测ID}]}。只定位需解释的人物指称，不重写整段。叙述定位词用narrative并选当时该身份场合适合的称呼，不能拼所有旧名。引语中实际说出的词用quote，原话保留；不要为改变原话把它冒充叙述。模糊或缺证时unresolved，不能全局把名字换成代词。一个名字在正文多次出现逐处绑定；不要把整句当作人物。
本地负责定位、校验时间可达性、替换叙述定位词并保持其余正文。已确立before只表示明确先后，未知顺序不可按ID大小补造。系统真名与未来身份不得倒灌。输出为待审语义提案，不是新剧情。'''


def accept_binding_review(acquisition, data, before=()):
    if set(data)!={'views','names','revelations','decisions'}:raise ValueError('identity binding contract')
    packet=build_tasks(acquisition)
    registry=IdentityViews(packet['system_scopes'],before)
    observers=set(acquisition['views'])
    # This is a proposal boundary, not proof that the model judged the plot correctly.
    for row in data['views']:
        if row['observer'] not in observers or row['entity'] not in observers:raise ValueError('unknown identity participant')
        registry.add_view(**row)
    for row in data['names']:
        if row['speaker'] is not None and row['speaker'] not in observers:raise ValueError('unknown name speaker')
        registry.add_name(**row)
    for row in data['revelations']:registry.add_revelation(**row)
    result=assemble(acquisition,data['decisions'],registry)
    return dict(result=result,registry=dict(views=registry.views,names=registry.names,revelations=registry.revelations),
                status='candidate',before=deepcopy(list(before)))


KEYED_SYSTEM='''你是故事外的称呼核对员。输入tasks已由本地绑定接收者observer、当前范围at和实际获取正文content；system_scopes供查该范围的原文。不要重建角色、任务或实体编号，不改变获取范围。
只给每个任务的正文做人物指称定位：叙述中的系统真名或{{实体ID}}应当按这个接收者在这段情节已获知的称呼呈现；普通代词如自己/他可以原样保留，无需全部换名字；实际引语的名字不改。根据原文谁称呼谁、自我介绍和当前交互判断，不把作者名字当听到的名字，不把同实体的多个身份自动连接。
输出JSON {"tasks":{"输入任务ID":{"status":"reviewed/unresolved","mentions":[{"text":"需要处理的正文原词","occurrence":0,"role":"narrative/quote","entity":"系统实体ID","label":"这次适合的已获知称呼","evidence":[{"scope":"已有范围ID","quote":"该范围原文逐字片段"}]}]}}}。
任务接收者不再输出，本地绑定；不要自行给name/view编号。叙述定位词narrative才按label呈现，quote保留原词，label仍可填原词。occurrence是text在本任务content中从0计第几处。证据必须逐字来自source_refs.quote，不能补引号或改标点；当前小样不提供跨范围时间证明，narrative称呼必须有本任务at范围的获知依据，否则unresolved，不能猜时间先后。没有需替换的指称可reviewed且mentions为空。不要重写整句或把普通代词全部替换为称号。只核对人物指称，其他内容保持。'''


def accept_keyed_names(acquisition,data,entity_labels=(),speech_binding=None):
    packet=build_tasks(acquisition,entity_labels)
    if set(data)!={'tasks'} or not isinstance(data['tasks'],dict) or not set(data['tasks'])<=set(packet['tasks']):raise ValueError('name task contract')
    registry=IdentityViews(packet['system_scopes'])
    decisions={}
    evidence_pending=[]
    entities=set(acquisition['views'])
    for tid,row in data['tasks'].items():
        task=packet['tasks'][tid]
        if set(row)!={'status','mentions'} or row['status'] not in {'reviewed','unresolved'}:raise ValueError('name task fields')
        mapped=[]
        evidence_failed=False
        for m in row['mentions']:
            if set(m)!={'text','occurrence','role','entity','label','evidence'} or m['entity'] not in entities:raise ValueError('name mention fields')
            if m['role']=='quote':
                mapped.append(dict(text=m['text'],occurrence=m['occurrence'],role='quote'));continue
            if speech_binding is not None:
                from .name_evidence import check_name_evidence
                check=check_name_evidence(speech_binding,acquisition,task['observer'],task['at'],m['label'],m['evidence'])
                if not check['eligible']:
                    evidence_failed=True
                    evidence_pending.append(dict(task=tid,text=m['text'],reason=check['reason']))
                    continue
            # A local identity snapshot, never a global alias merge. Extending
            # beyond this event requires the existing explicit temporal/view API.
            vid='view-'+digest([task['observer'],task['at'],m['entity']])[:24]
            nid='name-'+digest([vid,m['label'],m['evidence']])[:24]
            if vid not in registry.views:
                registry.add_view(id=vid,observer=task['observer'],entity=m['entity'],anchor=task['at'],evidence=m['evidence'])
            registry.add_name(id=nid,view=vid,at=task['at'],label=m['label'],speaker=None,mode='context',evidence=m['evidence'])
            mapped.append(dict(text=m['text'],occurrence=m['occurrence'],role=m['role'],view=vid,name=nid))
        decisions[tid]=dict(status='unresolved' if evidence_failed else row['status'],content_hash=task['content_hash'],mentions=mapped)
    return dict(result=assemble(acquisition,decisions,registry,entity_labels),registry=dict(views=registry.views,names=registry.names,revelations={}),status='candidate',evidence_pending=evidence_pending)
