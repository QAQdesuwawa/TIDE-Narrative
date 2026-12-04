"""Evidence-linked proposals across chapters; never rewrites source materials."""
from copy import deepcopy
import json,time
from pathlib import Path
from .pipeline import atomic,digest

VERSION='narrative-chapter-links-v1'
SYSTEM='''你是整理叙事案件材料的调查员。前一阶段已经洗去部分文学措辞，这一步核对相邻章节及待核对事项的衔接。你的工作是找原材料支持的关系，不续写故事、不重新摘要整章。
输入包括相邻两章的scenes和materials、此前pending问题、这些问题引用的carry_materials。编号是身份，章序是叙述顺序而非全部事件的发生顺序。scene是背景整理，participants可能存在重复别称，应以正文相互核对。未知不要补人、补地点或认定结果。
可提出的links类型：continues（同一过程或场景的接续）、time_before（明确先后）、same_referent（不同叫法指向同一人物/物件/事情）、clarifies（后文补足前文疑问）、conflicts（记录之间存在需核对的冲突）。每条from和to引用材料ID，focus说明具体连接的是其中哪件事或哪个对象，explanation简述依据。关系只针对focus；一条材料可能包含回忆和当前思考，不把整条内容全部强行前移或合并。先后不是因果，重复提及不自动成为解释。
区分人物猜测、别人说法、作者明确叙述。后文只是增加一种可能或重复疑问时，可以继续保留待核对，不宣称真相已确定。某人何时听说一件旧事，不等于旧事在此时发生。已有材料中的独立背景叙述不需要硬找跨章关系。
对之前的pending，只有输入材料确实回答了该问题才放入resolved，并引用依据材料；没回答的无需重复填写，本地会原样保留。新发现且影响身份、时间或经过的实际疑问可列pending；不要求找齐所有关系，不强求每个问题都解决。
返回JSON：{"links":[{"kind":"continues","from":"c001:b0001:m1","to":"c002:b0001:m1","focus":"所连接的具体过程或对象","explanation":"输入材料支持的关系及必要限定"}],"pending":[{"refs":["材料ID"],"question":"尚待后文明确的事项"}],"resolved":[{"id":"输入pending的ID","refs":["回答所依据的材料ID"],"explanation":"明确到何种程度"}]}。可以空数组。只交付这些记录，不改写材料。'''


def load_chapter(entry,root):
    folder=Path(root)/entry['output']
    packet=json.loads((folder/'rough-materials.json').read_text(encoding='utf-8'))
    prefix=f"c{entry['chapter']:03d}:"
    materials=[];scenes=[];provenance={}
    for m in packet['materials']:
        key=prefix+m['id']
        materials.append({'id':key,'scene':prefix+m['scene'] if m.get('scene') else None,
                          'subjects':m['subjects'],'kinds':m['kinds'],'content':m['content']})
        provenance[key]={'chapter':entry['chapter'],'file':str(folder/'rough-materials.json'),
                         'local_id':m['id'],'evidence':m['evidence']}
    for s in packet['scenes']:
        scenes.append({k:(prefix+s[k] if k=='id' else s[k]) for k in ('id','time','place','participants')})
    return {'chapter':entry['chapter'],'title':entry['title'],'scenes':scenes,'materials':materials},provenance


def assemble(left,right,pending,known):
    adjacent={m['id'] for c in (left,right) for m in c['materials']}
    refs=list(dict.fromkeys(r for p in pending for r in p['refs']))
    if any(r not in known for r in refs):raise ValueError('pending reference unavailable')
    return {'chapters':[deepcopy(left),deepcopy(right)],'pending':deepcopy(pending),
            'carry_materials':[deepcopy(known[r]) for r in refs if r not in adjacent]}


def validate(data,payload):
    if not isinstance(data,dict) or set(data)!={'links','pending','resolved'} or any(not isinstance(v,list) for v in data.values()):
        raise ValueError('connection fields')
    available={m['id'] for c in payload['chapters'] for m in c['materials']}|{m['id'] for m in payload['carry_materials']}
    pending={p['id'] for p in payload['pending']}
    def refs(xs):
        if not isinstance(xs,list) or not xs or any(not isinstance(x,str) or x not in available for x in xs):raise ValueError('connection evidence reference')
    def text(x):
        if not isinstance(x,str) or not x.strip():raise ValueError('connection text')
    for link in data['links']:
        if not isinstance(link,dict) or set(link)!={'kind','from','to','focus','explanation'}:raise ValueError('link fields')
        refs([link['from'],link['to']]);text(link['focus']);text(link['explanation'])
        if link['from']==link['to'] or link['kind'] not in {'continues','time_before','same_referent','clarifies','conflicts'}:raise ValueError('link kind/endpoints')
    for p in data['pending']:
        if not isinstance(p,dict) or set(p)!={'refs','question'}:raise ValueError('pending fields')
        refs(p['refs']);text(p['question'])
    ids=set()
    for r in data['resolved']:
        if not isinstance(r,dict) or set(r)!={'id','refs','explanation'} or not isinstance(r['id'],str) or r['id'] not in pending or r['id'] in ids:raise ValueError('resolved identity')
        ids.add(r['id']);refs(r['refs']);text(r['explanation'])
    return deepcopy(data)


def normalize_response(data):
    # An omitted pending/resolved list asserts no operation, never resolution.
    if isinstance(data,dict) and 'links' in data and set(data)<={'links','pending','resolved'}:
        missing=[k for k in ('pending','resolved') if k not in data]
        return {**data,**{k:[] for k in missing}},missing
    return data,[]


def advance(old,data,round_id):
    # Semantic resolutions are proposals, not authority to erase uncertainty.
    # Preserve pending until a separately reviewed reconciliation accepts them.
    active={p['id']:deepcopy(p) for p in old}
    for p in data['pending']:
        key='p-'+digest([sorted(set(p['refs'])),p['question']])[:16]
        active.setdefault(key,{'id':key,**deepcopy(p),'opened_at':round_id})
    return list(active.values())


def run_links(entries,root,output,complete,model='deepseek-flash',max_calls=9):
    root=Path(root);output=Path(output);output.mkdir(parents=True,exist_ok=True)
    chapters=[];provenance={}
    for entry in entries:
        c,origins=load_chapter(entry,root);chapters.append(c);provenance.update(origins)
    atomic(output/'provenance.json',provenance)
    known={};pending=[];all_links=[];resolution_proposals=[];rounds=[];calls=0
    for i,(left,right) in enumerate(zip(chapters,chapters[1:]),1):
        for c in (left,right):known.update({m['id']:m for m in c['materials']})
        payload=assemble(left,right,pending,known)
        request={'model':model,'thinking':{'type':'disabled'},'messages':[{'role':'system','content':SYSTEM},
                 {'role':'user','content':json.dumps(payload,ensure_ascii=False,separators=(',',':'))}],
                 'response_format':{'type':'json_object'},'max_tokens':7000}
        folder=output/f'round-{i:02d}';folder.mkdir(exist_ok=True);fp=digest(request)
        if (folder/'fingerprint.json').exists() and json.loads((folder/'fingerprint.json').read_text())!=fp:raise ValueError('changed connection request')
        atomic(folder/'fingerprint.json',fp);atomic(folder/'request.json',request)
        if (folder/'response.json').exists():wire=json.loads((folder/'response.json').read_text(encoding='utf-8'))
        else:
            if calls>=max_calls:break
            start=time.monotonic();wire=complete(request);calls+=1
            atomic(folder/'response.json',wire);atomic(folder/'timing.json',{'seconds':time.monotonic()-start})
        try:
            if wire['choices'][0].get('finish_reason') not in ('stop',None):raise ValueError('connection truncated')
            normalized,missing=normalize_response(json.loads(wire['choices'][0]['message']['content']))
            data=validate(normalized,payload)
        except (ValueError,KeyError,TypeError,IndexError) as e:
            atomic(folder/'error.json',{'error':str(e)});raise
        atomic(folder/'accepted.json',data)
        if missing:atomic(folder/'normalization.json',{'omitted_empty_operations':missing,'raw_unchanged':True})
        if (folder/'error.json').exists():
            atomic(folder/'previous-validation-error.json',json.loads((folder/'error.json').read_text(encoding='utf-8')))
            (folder/'error.json').unlink()
        pending=advance(pending,data,i);atomic(folder/'pending-after.json',pending)
        all_links.extend({'round':i,**l} for l in data['links'])
        resolution_proposals.extend({'round':i,**r} for r in data['resolved'])
        metric={'round':i,'chapters':[left['chapter'],right['chapter']],'user_characters':len(request['messages'][1]['content']),
                'adjacent_materials':sum(len(c['materials']) for c in payload['chapters']),
                'carry_materials':len(payload['carry_materials']),'pending_before':len(payload['pending']),
                'pending_after':len(pending),'usage':wire.get('usage',{}),'links':len(data['links']),'resolved':len(data['resolved'])}
        rounds.append(metric);atomic(folder/'metrics.json',metric)
        print(json.dumps(metric,ensure_ascii=True),flush=True)
    result={'version':VERSION,'complete':len(rounds)==max(0,len(chapters)-1),'new_calls':calls,
            'rounds':rounds,'links':all_links,'pending':pending,'resolution_proposals':resolution_proposals,
            'semantic_status':'model proposals; requires source review'}
    atomic(output/'result.json',result)
    return result
