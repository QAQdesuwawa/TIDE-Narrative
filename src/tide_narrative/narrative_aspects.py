"""Narrative function and actor-scoped content, separate from quoted evidence."""
from copy import deepcopy
from .pipeline import digest
from .interpretation import project,commit,evidence
from .entities import registry
from .quote_locator import locate

CATEGORIES={'time','place','action','expression','speech','thought','affect','author','state','history'}
PERSONAL={'action','expression','speech','thought','affect','history'}

DEFINITION='''按人物经历保留有依据的完整含义。category表示这项内容的主要叙述职责，不是互斥的切句命令，也不是必须填齐的清单。time是时间/先后表达，place是地点或场景位置，state是客观现场状态；action是人物行为，expression是神态/姿态，speech是说过的话，thought是具体回忆、判断、猜测、计划或决定，affect是心理感受、影响及原文表达的程度，history是人物实际经历过的往事或持续生活经历，author只放评价、解释等辅助说明。谁在叙述与叙述什么分开：作者叙述的过往也可为history，不因来自作者就挡在辅助说明里。当前处境不改成过往，性格评价不补造成具体经历。
同一人物的判断、感受、神态与行动可以关联表达，能自然理解时不为换标签强行切碎。时长、地点、程度可以保留在内容里；只有需要独立定位、接续或区分时才单列。原文只确定部分时间关系，就保留那部分；未知起止不补成钟点，已知的关键先后不能丢。没有独立字段不等于没有保留信息。
整理时核对：谁经历了什么、谁知道什么；是在说、想、猜，还是实际发生；反馈和行为的先后是否影响理解。若混在一起会改变这些含义，则分开表达；否则允许保留完整片段及其不确定性。想法不等于事实，感受不等于额外的具体判断；作者的评价辅助理解，不自动变成人物自知。文学修辞可以还原其描述的反应或程度，不增造事件或动机。
同一原材料的不同方面仍用同一个at回指，不成为独立事件。每条个人aspect只交付该actor自己的经历；共同原文可以支持多人的各自经历，但不能因此让人知道他人的内心。原文证据另存，不能直接用共同心理的整段证词代替各自内容。source_mode只标材料的表达来源：narration为叙述者陈述、speech为角色说法、thought为角色内心、unknown为不明确；它不表示人物亲眼看见。history须附source_mode和time_scope，time_scope用简短文字保留过去/持续/未明的实际时间范围，具体起止未知就说明未明确。at是材料出处，不把介绍出现的时点当成往事发生或人物获知的时点。本人经历不证明本人此刻正在回忆，也不证明其他人物知道。author/time/place/state的actor为null；个人部分使用已知人物ID。'''

SYSTEM='''你是分析叙事材料的案件调查员。任务是还原原文的叙述内容及归属，不是创作人物心理。输入每份材料的originals才是原文，已有content只作定位参考；entities是系统人物定位，不表示角色互知真名。
'''+DEFINITION+'''
返回一个JSON对象{"results":[{"material":"输入材料ID","aspects":[{"category":"thought","actor":"已有ID","content":"人物自己的具体想法，保留推测等性质","source_mode":"thought","evidence":[{"source":"原文ID","quote":"逐字原文片段"}]}],"unresolved":[]}]}。
每份输入材料恰好一项。没有原文支持的类别不用填；不能确定的归属写unresolved，不补齐所有类别。每个aspect须有其实际原文依据；作者所述本人的过往按history保留；作者知道的他人秘密或评价不自动变成人物所知。时间地点只从本份原文明写内容取，不编造钟点、不把比喻当地点。不要输出额外章节或重写原材料。'''

def validate_value(value,materials):
    category=value.get('category')
    if category not in CATEGORIES or value.get('at') not in materials or not isinstance(value.get('content'),str) or not value['content'].strip():raise ValueError('aspect contract')
    if 'source_mode' in value and value['source_mode'] not in {'narration','speech','thought','unknown'}:raise ValueError('aspect source mode')
    if 'about' in value and (not isinstance(value['about'],list) or any(not isinstance(x,str) or not x for x in value['about'])):raise ValueError('aspect about entities')
    if category=='history' and (not value.get('source_mode') or not isinstance(value.get('time_scope'),str) or not value['time_scope'].strip()):raise ValueError('history source and time scope')
    if category in PERSONAL:
        if not isinstance(value.get('actor'),str) or not value['actor']:raise ValueError('aspect actor')
    elif value.get('actor') is not None:raise ValueError('context aspect has no personal owner')

def build(ledger,ids):
    v=project(ledger);entities,_=registry(v['active']);sources={};tasks=[]
    for mid in ids:
        m=v['materials'][mid];originals=[]
        for e in m.get('evidence',[]):
            if 'unit' not in e:continue
            sid=mid.split(':')[0]+':'+e['unit']
            if sid not in v['materials']:raise ValueError('missing original source')
            sources[sid]=v['materials'][sid]['content'];originals.append(sid)
        if not originals:raise ValueError('no originals for aspect task')
        tasks.append(dict(id=mid,content=m['content'],originals=originals))
    return dict(state_hash=digest(ledger),entities=list(entities.values()),materials=tasks,sources=[dict(id=k,content=t) for k,t in sources.items()])

def accept(ledger,payload,data,request_hash,response_hash):
    if digest(ledger)!=payload['state_hash']:raise ValueError('stale aspect input')
    envelope_metadata={}
    if set(data)=={'type','results'} and data['type']=='json_object':
        envelope_metadata={'type':data['type']}
    elif set(data)!={'results'}:raise ValueError('aspect envelope')
    v=project(ledger);tasks={t['id']:t for t in payload['materials']};sources={s['id']:s['content'] for s in payload['sources']}
    entity_ids={e['id'] for e in payload['entities']};claims={};seen=set();held=[];unresolved={};context_used=[]
    context=payload.get('evidence_context',{})
    if any(mid not in tasks or not isinstance(refs,list) or any(ref not in sources for ref in refs) for mid,refs in context.items()):raise ValueError('undelivered evidence context')
    namespace='aspects:'+digest([request_hash,response_hash]+(['context-v2'] if context else []))[:16]
    for row in data['results']:
        mid=row['material']
        if mid not in tasks or mid in seen:raise ValueError('aspect coverage')
        seen.add(mid);unresolved[mid]=deepcopy(row.get('unresolved',[]))
        for i,a in enumerate(row['aspects']):
            try:
                value={k:deepcopy(a[k]) for k in ('category','actor','content')};value['at']=mid
                for field in ('source_mode','time_scope'):
                    if field in a:value[field]=deepcopy(a[field])
                validate_value(value,v['materials'])
                if value['actor'] is not None and value['actor'] not in entity_ids:raise ValueError('unknown aspect entity')
                es=[]
                for e in a['evidence']:
                    if e['source'] not in tasks[mid]['originals']+context.get(mid,[]):raise ValueError('aspect source scope')
                    loc=locate(sources[e['source']],e['quote'])
                    if loc['status']!='located':raise ValueError('aspect quote '+loc['status'])
                    if e['source'] not in tasks[mid]['originals']:context_used.append(dict(material=mid,index=i,source=e['source'],spans=loc['spans']))
                    for start,end in loc['spans']:es.append({**evidence(v['materials'],e['source'],sources[e['source']][start:end]),'span':[start,end]})
                if not es:raise ValueError('aspect evidence empty')
                key=namespace+':'+mid+':'+str(i)
                claims[key]=dict(kind='aspect',value=value,supports=[dict(evidence=es,depends=[])])
            except (ValueError,KeyError) as e:held.append(dict(material=mid,index=i,reason=str(e),proposal=deepcopy(a)))
    if seen!=set(tasks):raise ValueError('missing aspect task')
    return commit(ledger,transaction=namespace,base=v['revision'],materials={},claims=claims,revoke=[],receipt=dict(reviewer='model_aspect_analysis',request_hash=request_hash,response_hash=response_hash,held=held,unresolved=unresolved,envelope_metadata=envelope_metadata,context_evidence=context_used),binding='narrative-aspects-v1')

def personal_card(key,claim,event):
    """Only actor-scoped content is delivered; full supporting quotes stay local."""
    v=claim['value']
    return dict(claim=key,kind='aspect',category=v['category'],at=v['at'],event=event,content=v['content'],
                **{field:deepcopy(v[field]) for field in ('source_mode','time_scope') if field in v},
                source_refs=[dict(material=e['material'],version=e['version'],span=e.get('span')) for b in claim['supports'] for e in b['evidence']])
