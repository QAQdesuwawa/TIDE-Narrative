"""System interpretation is not character knowledge. Explicit second-stage grants."""
from copy import deepcopy
from pathlib import Path
from .pipeline import digest,atomic
from .bundle_transport import expand
from .chapter_bundle import accept,export_bundle
from .interpretation import project
from .entities import registry
from .quote_locator import locate
from .coreference import call_stage

SYSTEM='''你是叙事材料调查员，只整理系统层原文材料，不推断每个人知道什么，不写个人版记忆。结合上下文保留完整经历及行为、话语、心理、感受、背景；保留程度、否定、可能性和先后，不按神态或句子机械拆事件。作者讲的事实可用系统真名，人物说、想、猜不能变成客观事实。每个意义侧面回指同一material。
context.entities为已确认人物ID，直接复用，不重新建同一个人。新称号用alias绑定原entity，不授予角色知道真名。原文不改；材料content允许保义转述。过去与现在分清，未知不补时间。
只返回JSON：{"schema":"chapter-evidence-pool-v2","evidence_pool":{"e1":{"source":"u编号","quote":"逐字片段"}},"materials":[{"id":"m1","subjects":["原称呼"],"kinds":["行为"],"content":"完整经历","sources":["u编号"]}],"claims":[],"discourse":[]}。
claim为{id,kind,value,evidence:[e编号]}，真正依赖旧判断才加depends。此步kind只用aspect、alias、entity、time、question；没有新实体不用entity。不要输出knowledge/experience或人物视图，也不重建已确认实体。discourse此步留空，话语关系保留在经历正文，不兼做关系验收。
aspect.value={at:材料m编号,actor:经历者既有ID或null,category:action/expression/speech/thought/affect/history/author/state/time/place,content:该侧面意义,source_mode:narration/speech/thought/unknown}；history另带time_scope原文允许的过往范围。author/state/time/place的actor=null，about:[人物ID]可表描述对象。此处actor是经历归属，不表示获知。一个材料可有多个aspect，不把说出来的话另猜成私人心理。
alias.value={entity:既有ID,label:新称呼,at:材料ID}；entity.value={label:原称呼}；time.value={subject:材料ID,anchor:材料ID或null,relation:before/after/overlap/unknown,expression:原文时间含义}；question.value={question:未解点,focus:材料ID}。
evidence可以是支持判断的完整原文范围，不要求裁成某人听到的范围，此步不处理知情。'''

ACQUISITION='''你只判断人物从这段经历实际获得什么。系统材料已经整理，实体ID已经确认，不再整理事件、重建人名或连关系。
tasks的键由本地绑定接收角色，每个键只返回{"items":[{"at":"系统材料ID","mode":"heard/seen/read/self/unknown","content":"角色实际获得的具体含义","evidence":[{"source":"原文ID","quote":"逐字依据"}]}],"unresolved":["未明事项"]}。全部tasks键均需返回，不生成actor或claim ID。
一个系统材料不等于整段都进入人物记忆。只保留该角色自己经历或实际获得的内容；evidence用于证明获取关系，可含叙述；content是可交付的含义，不复制整段证词。听到一句话只能获得话语内容及其说话性质，不因附近作者描写而知道真名或他人内心。作者介绍某人的真实身份不表示其他人获知。人物自己的经历可用self，不能确定则留unresolved，不用unknown把猜测包装成已知。
content使用接收角色在当时知道的称呼或原文描述，实体系统真名只是定位。公开的话可保留原话；自己的行动、程度与感受也可保义转述。不抹掉怯意等细节，不捏造推断，不输出系统说明。没有证据的项目可不生成。材料保留在系统层不丢失，不必分给每个人。
sources是原文，system_claims是系统解释而非接收者知识；prior_knowledge只提供此前已记录的实际听到内容，不用后来身份倒灌。输出一个JSON对象，以tasks键为唯一顶层键。'''

def accept_system(ledger,payload,data,qhash,rhash,*,legacy=False):
    d=expand(data) if 'schema' in data else deepcopy(data)
    quarantined=[];claims=[]
    for c in d['claims']:
        if c['kind'] in {'knowledge','experience'}:
            if not legacy:raise ValueError('first stage cannot grant knowledge')
            quarantined.append(c);continue
        if c['kind']=='aspect':c['value']['scope']='system'
        claims.append(c)
    d['claims']=claims
    p=deepcopy(payload);p.pop('output_contract',None)
    result=accept(ledger,p,d,qhash,rhash)
    result['system_only']=True;result['quarantined_legacy_knowledge']=quarantined
    return result

def acquisition_packet(payload,result):
    v=project(result['ledger']);tx=result['ledger']['transactions'][-1]
    entities,_=registry(v['active'])
    tasks={f'person_{i+1}':dict(entity=k,system_labels=e['labels']) for i,(k,e) in enumerate(entities.items())}
    prior=[]
    for old in result['ledger']['transactions'][:-1]:
        for c in old['claims'].values():
            if c['kind']=='knowledge':prior.append(dict(actor=c['value']['actor'],at=c['value']['at'],delivered=c['value']['delivered']))
    return dict(tasks=tasks,sources=deepcopy(payload['units']),
      materials={k:m for k,m in tx['materials'].items() if m.get('type')=='cleaned'},
      system_claims=deepcopy(tx['claims']),prior_knowledge=prior)

def accept_acquisition(packet,data):
    # A transport wrapper carries no semantic decision; preserve raw response separately.
    if isinstance(data,dict) and set(data)=={'tasks'}:
        data=data['tasks']
    if not isinstance(data,dict) or set(data)!=set(packet['tasks']):raise ValueError('acquisition task coverage')
    sources={u['id']:u['text'] for u in packet['sources']};cards={};pending={}
    for slot,row in data.items():
        if set(row)!={'items','unresolved'} or not isinstance(row['items'],list) or not isinstance(row['unresolved'],list):raise ValueError('acquisition fields')
        actor=packet['tasks'][slot]['entity'];cards[actor]=[];pending[actor]=deepcopy(row['unresolved'])
        for item in row['items']:
            if set(item)!={'at','mode','content','evidence'} or item['at'] not in packet['materials'] or item['mode'] not in {'heard','seen','read','self','unknown'} or not isinstance(item['content'],str) or not item['content'].strip():raise ValueError('acquisition item')
            proof=[]
            for e in item['evidence']:
                if e['source'] not in sources:raise ValueError('acquisition source')
                hit=locate(sources[e['source']],e['quote'])
                if hit['status']!='located':raise ValueError('acquisition quote')
                proof.append(dict(source=e['source'],spans=hit['spans']))
            if not proof:raise ValueError('acquisition evidence')
            if item['mode']=='unknown':pending[actor].append(deepcopy(item));continue
            cards[actor].append(dict(at=item['at'],mode=item['mode'],content=item['content'],source_refs=proof))
    return dict(schema='character-acquisition-v1',status='candidate',cards=cards,unresolved=pending,packet_hash=digest(packet))

def run_acquisition(payload,result,output,complete):
    p=acquisition_packet(payload,result);folder=Path(output)/digest([ACQUISITION,p])
    atomic(folder/'packet.json',p)
    data,metrics=call_stage(ACQUISITION,p,folder,complete,lambda d:accept_acquisition(p,d),max_tokens=5000)
    return data,metrics
