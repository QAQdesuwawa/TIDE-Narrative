"""Mention-grounded retrieval and comparison, independent of chronology."""
from copy import deepcopy
import json
import time
from pathlib import Path
from .pipeline import atomic, digest

LOCATE = '''你是整理叙事案件的调查员。本轮只定位需要跨材料核对的指代，不建立时间或因果关系。
输入是一章已整理材料。找出有必要核对的称谓、身份不明的人物/物件或回指某件旧事的表述。不是给每个人名建任务，也不要求一定发现问题。每个目标引用材料ID和正文中连续原文quote；quote只定位要核对的对象，保留足以区分它的文字。一个材料可能有多个不同目标。
kind选person/object/event。search_terms是用于找候选的具体名字、称谓或经历特征，可以取上下文中的线索，不把预期答案编进去。不要仅用他、这个、事情等泛词。返回JSON：{"mentions":[{"material":"材料ID","quote":"正文连续片段","kind":"person","search_terms":["线索"]}]}。没有则空数组。'''

COMPARE = '''你是核对叙事材料指代的调查员。本轮只判断标出的目标具体指向谁/什么/哪次经历，不编排时间、不解释全部剧情。
输入materials是去重后的材料库，保留正文、场景和原文证据；targets中的quote是本轮核对对象；candidates是检索取回的可能对象，context只作理解上下文，不能因它们被放在一起就当已证实同指。retrieval说明只表示为何找到，不是真实性分数。reviewed_groups才是已审阅的同指连接，不得把候选当已确认。
对每个目标分别判断：same表示候选中有依据支持的同一对象/同一次经历；different表示有明确依据排除所列候选（不等于凭空创建新对象）；unresolved表示现有材料不能决定；need_evidence表示缺少能明确描述的材料，可给具体新查询词。同主题、同类现象、前因后果或先后发生，都不等于同一个对象。目标是回忆某次经历时，可指向该旧经历，而不是把当前回忆动作本身与旧事合并。
match引用具体候选材料及其中连续原文quote，不是整条材料里随便哪句话。basis引用支持判断的已给材料。没有足够证据时match留空。解释简短说明比较的双方及依据；保持原文当时知情，不改写正文。一次调用可以核对多个目标，但每项结果必须绑定自己的target编号。
返回JSON：{"decisions":[{"target":"目标编号","verdict":"same|different|unresolved|need_evidence","matches":[{"material":"候选ID","quote":"对应对象原文片段"}],"basis":["材料ID"],"explanation":"依据和限制","search_terms":[]}]}。same必须有matches；其他判定matches为空。仅need_evidence提出新查询词。'''


def catalog(chapters, provenance):
    records = {}
    for chapter in chapters:
        scenes = {s['id']: s for s in chapter['scenes']}
        for i, m in enumerate(chapter['materials']):
            records[m['id']] = {**deepcopy(m), 'chapter': chapter['chapter'], 'position': i,
                'scene_context': deepcopy(scenes.get(m.get('scene'))),
                'evidence': deepcopy(provenance[m['id']]['evidence'])}
    return records


def locate_validate(data, records):
    if not isinstance(data, dict) or set(data) != {'mentions'} or not isinstance(data['mentions'], list):
        raise ValueError('mention fields')
    result = []
    for m in data['mentions']:
        if set(m) != {'material', 'quote', 'kind', 'search_terms'}: raise ValueError('mention fields')
        if m['material'] not in records or not isinstance(m['quote'], str) or not m['quote'] or m['quote'] not in records[m['material']]['content']:
            raise ValueError('mention provenance')
        if m['kind'] not in {'person', 'object', 'event'}: raise ValueError('mention kind')
        terms(m['search_terms'])
        target = {**deepcopy(m), 'id': 'mention-'+digest([m['material'],m['quote'],m['kind']])[:16]}
        # Preserve all positions if the chosen wording occurs repeatedly; no guessed offset.
        text = records[m['material']]['content']; q = m['quote']
        target['occurrences'] = [[i,i+len(q)] for i in range(len(text)) if text.startswith(q,i)]
        if len(target['occurrences']) != 1: raise ValueError('mention span ambiguous; wider quote needed')
        if not any(r['id']==target['id'] for r in result): result.append(target)
    return result


def terms(xs):
    if not isinstance(xs, list) or any(not isinstance(x,str) or not x.strip() for x in xs):
        raise ValueError('search terms')


def retrieve(target, records, reviewed=()):
    """Keyword candidates plus explicitly reviewed membership; no semantic acceptance."""
    terms(target['search_terms']); hits = {}
    for key, record in records.items():
        if key == target['material']: continue
        matched = [t for t in target['search_terms'] if t in record['content']]
        if matched: hits[key] = {'material': key, 'retrieval': {'method': 'lexical', 'terms': matched}}
    for group in reviewed:
        if group.get('review') != 'accepted': raise ValueError('group not reviewed')
        if any(m['material']==target['material'] and m['quote']==target['quote'] for m in group['mentions']):
            for m in group['mentions']:
                if m['material'] not in records: raise ValueError('group source absent')
                if m['material'] != target['material']:
                    hits[m['material']] = {'material': m['material'], 'retrieval': {'method': 'reviewed_group', 'group': group['id']}}
    return sorted(hits.values(), key=lambda h: (records[h['material']]['chapter'],records[h['material']]['position']))


def assemble(targets, records, reviewed=()):
    packets=[]; needed=set()
    for target in targets:
        candidates=retrieve(target,records,reviewed)
        focus={target['material']} | {c['material'] for c in candidates}
        context=set()
        for key in focus:
            r=records[key]
            # Adjacent stored materials provide local wording, not inferred identities.
            context.update(k for k,v in records.items() if v['chapter']==r['chapter'] and abs(v['position']-r['position'])==1)
        needed |= focus | context
        packets.append({**deepcopy(target),'candidates':candidates,'context':sorted(context-focus),
                        'search_log':{'terms':target['search_terms'],'searched_materials':len(records),
                                      'no_lexical_match_is_not_rejection':True}})
    return {'targets':packets,'materials':{k:deepcopy(records[k]) for k in records if k in needed},
            'reviewed_groups':deepcopy(list(reviewed))}


def compare_validate(data, payload):
    if not isinstance(data,dict) or set(data)!={'decisions'} or not isinstance(data['decisions'],list): raise ValueError('decision fields')
    targets={t['id']:t for t in payload['targets']}; done=set()
    for d in data['decisions']:
        if set(d)!={'target','verdict','matches','basis','explanation','search_terms'}: raise ValueError('decision fields')
        if d['target'] not in targets or d['target'] in done: raise ValueError('target coverage')
        done.add(d['target']); target=targets[d['target']]
        if d['verdict'] not in {'same','different','unresolved','need_evidence'}: raise ValueError('verdict')
        if not isinstance(d['matches'],list) or (d['verdict']=='same') != bool(d['matches']): raise ValueError('match verdict')
        # Supporting evidence may use the shared, actually delivered library.
        # A matched identity must still belong to this target's candidate set.
        allowed=set(payload['materials'])
        if not isinstance(d['basis'],list) or not d['basis'] or any(x not in allowed for x in d['basis']): raise ValueError('target evidence')
        if not isinstance(d['explanation'],str) or not d['explanation'].strip(): raise ValueError('explanation')
        terms(d['search_terms'])
        if d['verdict']!='need_evidence' and d['search_terms']: raise ValueError('search outside retrieval operation')
        for match in d['matches']:
            if set(match)!={'material','quote'} or match['material'] not in {c['material'] for c in target['candidates']}: raise ValueError('match not candidate')
            record=payload['materials'][match['material']]
            if not quote_locations(record,match['quote']): raise ValueError('match quote')
    if done!=set(targets): raise ValueError('missing target')
    result=deepcopy(data)
    for d in result['decisions']:
        for match in d['matches']:
            match['quote_locations']=quote_locations(payload['materials'][match['material']],match['quote'])
    return result


def quote_locations(record, quote):
    if not isinstance(quote,str) or not quote: return []
    sources=[('content',record['content'])]+[(f'evidence[{i}].原文',e['原文']) for i,e in enumerate(record['evidence'])]
    return [{'field':field,'start':i,'end':i+len(quote)} for field,text in sources
            for i in range(len(text)) if text.startswith(quote,i)]


def followup_packet(target, decision, records, reviewed=()):
    """Continue only with new candidates; no model call and no forced resolution."""
    if decision['target'] != target['id']: raise ValueError('followup target')
    if decision['verdict'] != 'need_evidence': return {'status':'not_requested'}
    terms(decision['search_terms'])
    updated=deepcopy(target)
    updated['search_terms']=list(dict.fromkeys(target['search_terms']+decision['search_terms']))
    before={h['material'] for h in retrieve(target,records,reviewed)}
    after={h['material'] for h in retrieve(updated,records,reviewed)}
    if not after-before: return {'status':'waiting','reason':'no_new_candidate','target':updated}
    return {'status':'ready','new_candidates':sorted(after-before),'packet':assemble([updated],records,reviewed)}


def call_stage(system,payload,output,complete,validate, *, max_tokens=6000, decode=json.loads):
    output=Path(output); output.mkdir(parents=True,exist_ok=True)
    request={'model':'deepseek-flash','thinking':{'type':'disabled'},'messages':[{'role':'system','content':system},
        {'role':'user','content':json.dumps(payload,ensure_ascii=False,separators=(',',':'))}],
        'response_format':{'type':'json_object'},'max_tokens':max_tokens}
    fp=digest(request)
    if (output/'fingerprint.json').exists() and json.loads((output/'fingerprint.json').read_text())!=fp: raise ValueError('request changed')
    atomic(output/'fingerprint.json',fp);atomic(output/'request.json',request)
    new=not (output/'response.json').exists()
    if new:
        start=time.monotonic();wire=complete(request);atomic(output/'response.json',wire)
        atomic(output/'timing.json',{'seconds':time.monotonic()-start})
    else: wire=json.loads((output/'response.json').read_text(encoding='utf-8'))
    try:
        if wire['choices'][0].get('finish_reason') not in ('stop',None): raise ValueError('truncated')
        result=validate(decode(wire['choices'][0]['message']['content']))
    except (ValueError,TypeError,KeyError,IndexError) as e:
        atomic(output/'error.json',{'error':str(e)});raise
    atomic(output/'validated.json',result)
    if (output/'error.json').exists():
        atomic(output/'previous-error.json',json.loads((output/'error.json').read_text(encoding='utf-8')))
        (output/'error.json').unlink()
    return result, {'new_calls':int(new),'usage':wire.get('usage',{}),'input_chars':len(request['messages'][1]['content'])}
