"""Context is evidence; a mention is a location; a referent is a separate object."""
from copy import deepcopy
from .pipeline import digest
from .coreference_registry import mention, decision, snapshot
from .coreference import call_stage

SYSTEM = '''你是核对叙事原文指代的案件调查员。输入tasks指定需要核对的两份材料，windows标出每端待核对范围；contexts给完整上下文和原文证据。你的任务是在每端window内选择实际提及并绑定到对象，不能换去比较材料里其他主语。window是线索范围，不是一个对象；它可以含多个人，结合另一端辨明本次要对齐哪一个。
分开输出两张表：objects是本轮所指对象，每个对象一个临时key、名称label和种类kind(person/object/event)；bindings是原文位置到objects的绑定。对象名称是说明，不是原文引用。绑定text必须从该端context.content逐字选出实际承担指代的最小文字，occurrence是该文字在content中第几次出现（从0开始）。上下文已另给，不必为了唯一定位把一句话全抄入text；相同短词出现多次用occurrence区分。不要拼接原文。
一个句子可以有多个对象，各自选各自的提及。例如通用的多人并列结构中，分别选对应的人名或称谓，不把并列短语绑定为其中一个人。代词可以作为提及，身份判断由上下文原文支持。不能确定则对象填null，relation用unknown。
每个task给left和right绑定，包含text、occurrence、object（objects中的key或null）。同一对象在不同task中复用同一个key，不同对象使用不同key；same两端object应相同，different两端不同，unknown不确认连接。不要根据名字相同直接认定对象相同，不推导额外时间和因果关系。
返回JSON：{"objects":[{"key":"o1","label":"所指对象说明","kind":"person"}],"bindings":[{"task":"输入ID","left":{"text":"实际指代文字","occurrence":0,"object":"o1"},"right":{"text":"实际指代文字","occurrence":0,"object":"o1"},"relation":"same","basis":["实际交付材料ID"],"reason":"简短证据"}]}。每个task恰好一项；不要输出字符起止数字，由本地根据text和occurrence计算。'''


def validate(data, packet, records):
    if set(data)!={'objects','bindings'}:raise ValueError('binding contract required; legacy quote is context, not a binding')
    objects={}
    for o in data['objects']:
        if set(o)!={'key','label','kind'} or not isinstance(o['key'],str) or not o['key'] or o['key'] in objects or o['kind'] not in {'person','object','event'} or not isinstance(o['label'],str) or not o['label'].strip():raise ValueError('object definition')
        objects[o['key']]=deepcopy(o)
    tasks={t['id']:t for t in packet['tasks']};seen=set();bindings=[];span_objects={}
    for b in data['bindings']:
        if set(b)!={'task','left','right','relation','basis','reason'} or b['task'] not in tasks or b['task'] in seen:raise ValueError('task coverage')
        seen.add(b['task']);t=tasks[b['task']];row=deepcopy(b)
        if b['relation'] not in {'same','different','unknown'} or not b['basis'] or any(k not in packet['contexts'] for k in b['basis']) or not b['reason'].strip():raise ValueError('relation evidence')
        for side in ('left','right'):
            m=b[side]
            if set(m)!={'text','occurrence','object'}:raise ValueError('mention fields')
            text=packet['contexts'][t[side]]['content'];q=m['text'];idx=m['occurrence'];obj=m['object']
            if not isinstance(q,str) or not q or type(idx) is not int or idx<0:raise ValueError('mention location')
            positions=[i for i in range(len(text)) if text.startswith(q,i)]
            if idx>=len(positions) or (obj is not None and obj not in objects):raise ValueError('mention source/object')
            start=positions[idx];loc=dict(field='content',start=start,end=start+len(q))
            window=t['windows'][side]
            if not(window['start']<=start and loc['end']<=window['end']):raise ValueError('mention outside task window')
            endpoint=dict(material=t[side],text=q,location=loc,object=obj)
            if obj is not None:
                endpoint['mention']=mention(records,t[side],q,objects[obj]['kind'],loc)
                key=(t[side],start,start+len(q))
                if key in span_objects and span_objects[key]!=obj:raise ValueError('one occurrence bound to conflicting objects; retain unresolved')
                span_objects[key]=obj
            row[side]=endpoint
        a,bobj=b['left']['object'],b['right']['object']
        if b['relation']=='same' and (a is None or a!=bobj):raise ValueError('same binding inconsistency')
        if b['relation']=='different' and (a is None or bobj is None or a==bobj):raise ValueError('different binding inconsistency')
        bindings.append(row)
    if seen!=set(tasks):raise ValueError('missing task')
    return dict(objects=list(objects.values()),bindings=bindings)


def commit(result, records, ledger, reviewer):
    output=deepcopy(ledger)
    for b in result['bindings']:
        if b['relation']=='unknown':continue
        a,c=b['left']['mention'],b['right']['mention']
        if a['kind']!=c['kind'] or a['id']==c['id']:continue
        d=decision(a,c,b['relation'],b['basis'],records,reviewer)
        d['binding']=deepcopy(b)
        if not any(e.get('id')==d['id'] for e in output):output.append(d)
    return output


def resolve(endpoint,records,ledger):
    """Reuse already confirmed occurrence; labels never act as identity keys."""
    state=snapshot(records,ledger)
    group=state['membership'].get(endpoint['id'])
    if not group or group in state['conflicts'] or len(state['groups'][group])<2:return None
    return dict(object_id='object-'+digest(sorted(m['id'] for m in state['groups'][group]))[:24],
                mentions=state['groups'][group],proof=[e['id'] for e in state['active'] if e['relation']=='same' and state['membership'][e['left']['id']]==group])


def run(packet,records,folder,complete):
    return call_stage(SYSTEM,packet,folder,complete,lambda d:validate(d,packet,records))
