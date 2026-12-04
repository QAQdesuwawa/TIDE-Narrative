"""Experimental discourse organization; never a causal or knowledge update."""
from copy import deepcopy
from . import narrative_aspects as aspects
from .pipeline import digest
from .quote_locator import locate

RELATIONS={'background','elaboration','response','continuation','contrast','explanation','result'}
SYSTEM=aspects.SYSTEM.split('返回一个JSON对象')[0]+'''
先理解原文这些内容为什么放在一起，再按人物经历交付aspect：内容性质、话语作用、来源归属是不同维度。一个往事可以同时为当前反应提供背景；话语上的解释不等于已证明的现实因果。相邻不自动表示回应或因果。保持背景、变化及结果的连贯含义，修饰时地可留在正文；辅助内容不因非人物内心而丢弃。不要为多画关系而拆碎，也不强造隐藏问题。
只返回JSON对象，顶层为results和discourse。results每项{material,aspects,unresolved}，每个aspect仍用category/actor/content/source_mode/evidence，history还需time_scope；evidence为[{source,quote}]，quote逐字原文。每个输入material恰好一项。各行aspects按数组从0开始编号，编号只是本次定位，不代表时间。
discourse为可选联系数组，无则[]。每条{from:[{material,aspects:[编号,...]},...],to:[{material,aspects:[编号,...]},...],relation,evidence:[{source,quote}]}。from和to各自是一组完整内容，可跨材料；数组列出组成员，不代表组内发生顺序。建立一条组到组的联系，不为每对成员重复连边。
方向按关系含义读取：explanation是from提供的解释/理由说明to；background是from为to提供背景；elaboration是from展开to；response是from回应to的提议/问题/表达；result是from所述变化之后的结果写在to；continuation是from继续发展为to；contrast是两组对比。不按原文先后统一填from/to。例如若后文说明前文理由，explanation从后文理由指向前文被解释内容。先核对“谁解释谁/谁回应谁”，再填端点，不需要输出额外推理。
每条引用可以来自端点原文或其evidence_context；evidence_context是本地提供的已交付相邻原文，只扩充证据位置，不是人物获得的新知识。aspect同样可以显式引用自己的evidence_context。来源仍逐字定位，人物所属和时间性质仍按原文判断；不能以相邻或引用为理由授予知情。
不必连齐材料。source_sequence只表示原文排列，不证明事件先后；有间隔不补中间故事。关系是读者理解层的组织，不证明人物之间传递了私人想法，也不自动成为确认的事实因果。

'''

def accept(ledger,payload,data,request_hash,response_hash):
    envelope_metadata={}
    if set(data)=={'type','results','discourse'} and data['type']=='json_object':
        envelope_metadata={'type':data['type']}
    elif set(data)!={'results','discourse'}:raise ValueError('discourse envelope')
    updated=aspects.accept(ledger,payload,{'results':data['results']},request_hash,response_hash)
    last=updated['transactions'][-1]
    # Accepted aspect IDs retain their original model-array indices.
    endpoints={}
    for key,c in last['claims'].items():
        endpoints[(c['value']['at'],int(key.rsplit(':',1)[1]))]=key
    tasks={t['id']:t for t in payload['materials']}
    sources={s['id']:s['content'] for s in payload['sources']}
    links=[];held=[];normalizations=[]
    for i,link in enumerate(data['discourse']):
        try:
            if link['relation'] not in RELATIONS:raise ValueError('unknown discourse relation')
            ends=[];allowed=set()
            for field in ('from','to'):
                endpoint=link[field]
                members=endpoint if isinstance(endpoint,list) else [endpoint]
                if not members:raise ValueError('empty discourse group')
                group=[]
                for e in members:
                    numbers=e.get('aspects',e.get('aspect'))
                    if type(numbers) is int:numbers=[numbers]
                    if not isinstance(numbers,list) or not numbers or any(type(n) is not int for n in numbers):raise ValueError('aspect indices')
                    for number in numbers:
                        key=endpoints[(e['material'],number)]
                        if key in group:raise ValueError('duplicate group member')
                        group.append(key)
                    allowed.update(tasks[e['material']]['originals'])
                    allowed.update(payload.get('evidence_context',{}).get(e['material'],[]))
                ends.append(group)
                if isinstance(endpoint,dict):normalizations.append(dict(link=i,field=field,original=deepcopy(endpoint),normalized=group))
            if set(ends[0]) & set(ends[1]):raise ValueError('overlapping discourse groups')
            proof=[]
            for e in link['evidence']:
                if e['source'] not in allowed:raise ValueError('discourse source scope')
                hit=locate(sources[e['source']],e['quote'])
                if hit['status']!='located':raise ValueError('discourse quote '+hit['status'])
                proof.append(dict(source=e['source'],quote=e['quote'],spans=hit['spans']))
            if not proof:raise ValueError('empty discourse evidence')
            links.append(dict(source=ends[0],target=ends[1],relation=link['relation'],evidence=proof))
        except (KeyError,ValueError,TypeError) as exc:
            held.append(dict(index=i,reason=str(exc),proposal=deepcopy(link)))
    organization=dict(schema='discourse-trial-v2-groups',status='model_proposed',
       meaning='text organization only; no causal, time or knowledge grant',
       ledger_hash=digest(updated),request_hash=request_hash,response_hash=response_hash,links=links,held=held,normalizations=normalizations,envelope_metadata=envelope_metadata)
    return dict(ledger=updated,organization=organization)


def with_adjacent_context(payload):
    """Attach explicit neighboring delivered paragraphs, never infer story time."""
    result=deepcopy(payload)
    sequence=result.get('source_sequence',{})
    if sequence.get('contiguous') is not True:raise ValueError('continuous input required')
    ids=sequence.get('ids',[])
    supplied={s['id'] for s in result['sources']}
    if len(ids)!=len(set(ids)) or set(ids)!=supplied:raise ValueError('source sequence coverage')
    positions={sid:i for i,sid in enumerate(ids)}
    context={}
    for row in result['materials']:
        neighbors=set()
        for sid in row['originals']:
            i=positions[sid]
            for j in (i-1,i+1):
                if 0<=j<len(ids) and ids[j] not in row['originals']:neighbors.add(ids[j])
        context[row['id']]=sorted(neighbors,key=positions.get)
    result['evidence_context']=context
    return result
