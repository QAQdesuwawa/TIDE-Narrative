"""Single-call source-to-bundle adapter; discourse is not world causality."""
from copy import deepcopy
from . import chapter_interpretation as chapter
from . import discourse_trial as discourse
from .interpretation import project,actor_view
from .entities import registry
from .pipeline import digest
from .quote_locator import locate

def packet(ledger,units,chapter_number,**kwargs):
    result=chapter.packet(ledger,units,chapter_number,**kwargs)
    result['output_contract']='chapter-evidence-pool-v2'
    return result

SYSTEM=chapter.SYSTEM.replace('最外层仅materials、claims、revoke三个数组','最外层为materials、claims、revoke、discourse四个数组')
# Replace the example envelope too; do not append a contradictory output contract.
SYSTEM=SYSTEM.replace('"revoke":[]}', '"revoke":[],"discourse":[]}')
# The legacy chapter example uses names in actor slots, contradicting its ID contract.
a=SYSTEM.index('以下是结构示意');b=SYSTEM.index('其他kind同样',a)
SYSTEM=SYSTEM[:a]+'''结构示意仅展示字段，实际正文与证据取自原文：
{"materials":[{"id":"m1","subjects":["原文称呼"],"kinds":["内心"],"content":"原文实际内容","sources":["u0001"]}],"claims":[{"id":"j1","kind":"entity","value":{"label":"原文称呼"},"evidence":[{"source":"u0001","quote":"原文称呼"}],"depends":[]},{"id":"j2","kind":"aspect","value":{"at":"m1","actor":"j1","category":"thought","content":"原文实际想法","source_mode":"thought"},"evidence":[{"source":"u0001","quote":"实际想法的原文"}],"depends":[]}],"revoke":[],"discourse":[]}
interaction的value={participants:[人物ID],phases:[{id:阶段ID,materials:[材料ID]}],before:[[较早阶段ID,较晚阶段ID]]}；knowledge的value={actor:人物ID,at:获知材料ID,acquisition:原文明示方式,delivered:[{source:原文ID,quote:实际所知原文}],interaction:交互判断ID（可省）,phase:阶段ID（可省）}。
'''+SYSTEM[b:]
SYSTEM+='''
话语组织与人物经历同时交付，不另写摘要。discourse每条{from:[本次aspect判断j编号,...],to:[本次aspect判断j编号,...],relation,evidence:[{source,quote}]}。两端各是一组内容，保留一条组关系，不拆成两两边。可以不连接；背景、反应、结果不因非人物内心而遗漏。它是读者理解层的关系，不授予人物知情，不更新世界因果或时间。
方向：explanation理由解释→被解释内容；background背景→主体内容；elaboration展开→被展开内容；response回应→被回应表达；result前述变化→结果；continuation前段→后续；contrast两组对比。不依原文顺序统一定方向。原文排在后面的理由仍可解释前面提议。端点引用你本次实际输出的aspect j编号，不能引用材料m或人物entity。
全部已提供原文可作为明确引用的依据，相邻段也保留原source和逐字引文，不以引用或在场推出知情；来源不等于谁知道。缺少的关系保持未明，不强造问题，不补全未给出的前章。'''

def accept(ledger,payload,data,request_hash,response_hash):
    role_contract=data.get('schema')=='chapter-evidence-pool-v2'
    if payload.get('output_contract')=='chapter-evidence-pool-v2' and not role_contract:
        raise ValueError('output contract version mismatch')
    if 'schema' in data:
        from .bundle_transport import expand
        data=expand(data)
    metadata={}
    # Only repair an unambiguous current-source prefix. Never relabel an old source.
    data=deepcopy(data)
    old_sources={x['id'] for x in payload['context']['sources']}
    source_map={f"c{payload['chapter']:03d}:"+u['id']:u['id'] for u in payload['units']
                if f"c{payload['chapter']:03d}:"+u['id'] not in old_sources}
    repairs=[]
    def source_ref(value):
        if value in source_map:
            repairs.append(dict(original=value,local=source_map[value]))
        return source_map.get(value,value)
    for m in data['materials']:m['sources']=[source_ref(x) for x in m['sources']]
    for c in data['claims']:
        for e in c['evidence']:e['source']=source_ref(e['source'])
        for e in c['value'].get('delivered',[]):e['source']=source_ref(e['source'])
    for edge in data['discourse']:
        for e in edge['evidence']:e['source']=source_ref(e['source'])
    if repairs:metadata['source_prefix_repairs']=repairs
    if data.get('type')=='json_object':metadata['type']=data['type'];data={k:v for k,v in data.items() if k!='type'}
    if set(data)!={'materials','claims','revoke','discourse'}:raise ValueError('bundle envelope')
    base={k:data[k] for k in ('materials','claims','revoke')}
    updated=chapter.accept(ledger,base,payload,request_hash,response_hash,binding='chapter-bundle-v1')
    v=project(updated);prefix=chapter.namespace(payload)
    accepted=updated['transactions'][-1]['claims']
    delivered_aspects={c['id'] for c in payload['context']['interpretations'] if c['kind']=='aspect'}
    sources={prefix+u['id']:u['text'] for u in payload['units']}
    sources.update({x['id']:x['content'] for x in payload['context']['sources']})
    links=[];held=[]
    for i,link in enumerate(data['discourse']):
        try:
            if role_contract and link.get('relation')=='response' and not {'reply','responds_to'}<=set(link):
                raise ValueError('response role endpoints required')
            if link.get('relation')=='response' and ('reply' in link or 'responds_to' in link):
                if 'from' in link or 'to' in link:raise ValueError('mixed response endpoint contracts')
                link={**link,'from':link['reply'],'to':link['responds_to']}
            if link['relation'] not in discourse.RELATIONS:raise ValueError('relation')
            ends=[]
            for side in ('from','to'):
                ids=link[side]
                if not isinstance(ids,list) or not ids or any(not isinstance(x,str) for x in ids):raise ValueError('group IDs')
                group=[prefix+x if prefix+x in accepted else x for x in ids]
                if len(set(group))!=len(group):raise ValueError('duplicate group member')
                if any((k not in accepted and k not in delivered_aspects) or k not in v['active'] or v['active'][k]['kind']!='aspect' for k in group):raise ValueError('inactive or undelivered aspect endpoint')
                ends.append(group)
            if set(ends[0]) & set(ends[1]):raise ValueError('overlapping groups')
            proof=[]
            for e in link['evidence']:
                sid=prefix+e['source'] if prefix+e['source'] in sources else e['source']
                if sid not in sources:raise ValueError('undelivered source')
                hit=locate(sources[sid],e['quote'])
                if hit['status']!='located':raise ValueError('quote '+hit['status'])
                proof.append(dict(source=sid,quote=e['quote'],spans=hit['spans']))
            if not proof:raise ValueError('empty evidence')
            links.append(dict(source=ends[0],target=ends[1],relation=link['relation'],evidence=proof))
        except (ValueError,KeyError,TypeError) as exc:held.append(dict(index=i,reason=str(exc),proposal=deepcopy(link)))
    return dict(ledger=updated,organization=dict(schema='chapter-discourse-v1',status='model_proposed',ledger_hash=digest(updated),request_hash=request_hash,response_hash=response_hash,links=links,held=held,envelope_metadata=metadata))

def export_bundle(result):
    ledger=result['ledger'];v=project(ledger);entities,_=registry(v['active'])
    materials={k:m for k,m in v['materials'].items() if m.get('type')=='cleaned'}
    bundle=dict(schema='narrative-bundle-v1',ledger=deepcopy(ledger),organization=deepcopy(result['organization']),
      materials=materials,entities=entities,
      review=dict(pending=deepcopy(v['pending']),needs_review=[k for k,s in v['status'].items() if s=='needs_review'],semantic_validation='not_established_by_structure'),
      character_views={eid:actor_view(ledger,eid,set(materials)) for eid in entities},
      scope='all supplied materials; not a simulated character knowledge cut at an invented date')
    if 'reconciliation' in result:
        bundle['reconciliation']=deepcopy(result['reconciliation'])
    return bundle

def verify_bundle(bundle):
    if bundle.get('schema')!='narrative-bundle-v1':raise ValueError('bundle schema')
    if digest(bundle['ledger'])!=bundle['organization']['ledger_hash']:raise ValueError('ledger changed')
    inputs=dict(ledger=bundle['ledger'],organization=bundle['organization'])
    if 'reconciliation' in bundle:inputs['reconciliation']=bundle['reconciliation']
    rebuilt=export_bundle(inputs)
    if rebuilt!=bundle:raise ValueError('projection mismatch')
    return True

# Default for new bundle requests; old frozen requests remain replayable.
from .bundle_transport import prompt as _transport_prompt
SYSTEM=_transport_prompt(SYSTEM)
SYSTEM=SYSTEM.replace('discourse每条{from:[本次aspect判断j编号,...],to:[本次aspect判断j编号,...],relation,evidence:[e编号]}。',
    'discourse按关系选择端点字段：response使用{relation:"response",reply:[回应内容的aspect ID],responds_to:[被回应内容的aspect ID],evidence:[e编号]}，由本地装配方向，不另写from/to；其他关系使用{from:[aspect ID],to:[aspect ID],relation,evidence:[e编号]}。')
SYSTEM=SYSTEM.replace('端点引用你本次实际输出的aspect j编号，不能引用材料m或人物entity。',
    '端点引用本次aspect局部j编号，或context实际交付的既有aspect完整ID，不能引用材料m或人物entity。新内容回应旧话时直接回指旧aspect，不重建旧内容。')
SYSTEM=SYSTEM.replace('已知人物的新称呼通过alias判断',
    '本次公开选定或明确使用的新称号属于已有人的新称呼，不是新人；在材料和实际获知原话之外，用alias记录系统对应及出现材料。已知人物的新称呼通过alias判断')
SYSTEM=SYSTEM.replace('其content是对应人物自己的经历表达，原文evidence另作依据。',
    '其content是对应人物自己的经历表达，原文evidence另作依据。actor/about是系统实体定位，content则按该actor当时实际能认识的称呼描述他人；叙述者知道真名不等于经历者知道。称呼未明可保留原文的“对面的人”等描述，不把系统实体label写入个人正文。本人自称或本人知道的姓名可正常保留。原文证据和materials仍保留叙述者措辞，不混入个人知情。')
SYSTEM=SYSTEM.replace('chapter-evidence-pool-v1','chapter-evidence-pool-v2')
from .meaning_contract import compose as _meaning_contract
SYSTEM=_meaning_contract(SYSTEM)
