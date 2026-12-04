"""Propose mention links, independently audit originals, then reuse accepted links."""
from copy import deepcopy
from .pipeline import digest
from .coreference import quote_locations
from .coreference_registry import mention, decision, snapshot

PROPOSE = '''你是整理叙事案件的调查员，负责第二遍串联。第一遍已洗出材料，当前任务只连接明确的指代：同一人物、同一物件、回指同一次经历。不是相似主题，不是因果或时间先后。
current_chapter是本轮章号；index含截至本章的材料正文，confirmed_groups是已验收的提及连接，可以复用，不重复证明组内关系。重点处理本章与前文的衔接及后文澄清的旧指代；允许同章同材料中不同提及连接。不要给每次名字出现都建关系，选择实际有助于理解材料链的指代。不要把人的属性是否成立与人的身份混为一谈。
每条link给left/right两端：material、quote、kind。quote必须是content里唯一定位的连续原文，kind为person/object/event。用具体片段指向对象，不把整条多对象材料当成对象。依据不足就留pending，不能补造名字、认定猜测。旧事被想起可回指旧经历，但不把当前想起动作本身与旧事合并。
返回JSON：{"links":[{"left":{"material":"ID","quote":"原文片段","kind":"person"},"right":{"material":"ID","quote":"原文片段","kind":"person"},"reason":"为何值得核对"}],"pending":[{"material":"ID","quote":"原文片段","question":"缺哪条材料或什么尚不明确"}]}。允许空数组。每对独立，不强求全部连上。'''

AUDIT = '''你是核对原始叙事证据的案件调查员，负责独立第三遍验收。pairs是待核对的两端线索，不是已证实对象；originals提供原文、清洗正文和场景。
先在两端各自材料的content内定位实际要比较的一个对象或一次经历，返回left/right的material、quote、kind。quote为唯一定位的连续片段，可将原提案过宽、包含多人的片段缩到实际对象，也可纠正提案选错的片段；不能换到其他材料。kind为person/object/event。对象是名词指向的人或物，不能把其相关现象当成它本身；一句包含多人时分别定位，不把集合变成其中一人。需要结合原文才能判断的照原文核对，清洗正文只供定位。
然后判断两端same/different/unknown。same表示同一人物、物件或一次经历，不是相关、相似、原因与结果、证据与推论、身体部位与受伤事件。different只排除这两个明确端点；不能明确端点或身份时unknown，保持原提案端点以便后续查找。人物猜测不升级为作者确认，后文身份不改写当时知情。
每条basis只能引用本对allowed里的实际原文，reason简述证据及端点是否修正。缺证据用needed提出需查的材料线索。只审核指代，不建立时间或因果关系。
返回JSON：{"reviews":[{"pair":"编号","left":{"material":"左端原ID","quote":"content连续片段","kind":"person"},"right":{"material":"右端原ID","quote":"content连续片段","kind":"person"},"relation":"same|different|unknown","basis":["ID"],"reason":"证据说明","needed":[]}]}。每对恰好一项；needed仅unknown填写。'''

FOCUS_AUDIT = '''你是根据原文核对身份的案件调查员。输入pairs.left/right.quote只是待查上下文，不是已经划定的对象边界。originals提供原文证据和可定位的content。
本轮产物是一条对象连接。请先分别从左右端材料的content选出唯一定位的对象锚点，再根据原文判断连接。锚点只指本次要连的一个人、一个物件或一次经历；解释整句话的reason不充当锚点。上下文可同时提到多人，但同一整句不能分别作为其中每个人的身份端点。应当取实际人名、称谓、代词或事件短语；若单字多次出现，扩到能定位且仍明确指该对象的片段。不能确定单一对象时返回unknown，不建立连接。
左右是两次提及，不同措辞或不同说话人不代表不同对象。same指同一实体或经历；different指明确的两个不同对象；unknown指证据不足。只有关联、时间相同、证据与猜测相连，不够成为same。以实际原文判断，不延续输入提案的结论。
输出JSON：{"reviews":[{"pair":"输入编号","left_anchor":{"quote":"左材料content的连续原文","kind":"person|object|event"},"right_anchor":{"quote":"右材料content的连续原文","kind":"person|object|event"},"relation":"same|different|unknown","basis":["实际交付原文ID"],"reason":"两端具体指什么及证据","needed":[]}]}。每对一条；缺证据时needed给出补查需求，其余为空。对象锚点与论证文本是分别消费的字段，最后确认reason解释的双方正是两个anchor所指的双方。'''


def partition_focus_audit(data,packet):
    if set(data)!={'reviews'} or not isinstance(data['reviews'],list):raise ValueError('focus envelope')
    pairs={p['id']:p for p in packet['pairs']};converted=[]
    for row in data['reviews']:
        if set(row)!={'pair','left_anchor','right_anchor','relation','basis','reason','needed'} or row['pair'] not in pairs:raise ValueError('focus fields')
        new={k:deepcopy(row[k]) for k in ('pair','relation','basis','reason','needed')}
        for side in ('left','right'):
            anchor=row[side+'_anchor']
            if set(anchor)!={'quote','kind'}:raise ValueError('anchor fields')
            new[side]={'material':pairs[row['pair']][side]['material'],**anchor}
        converted.append(new)
    return partition_audit({'reviews':converted},packet)


def proposal_packet(records, chapter, ledger):
    visible={k:v for k,v in records.items() if v['chapter']<=chapter}
    state=snapshot(visible, ledger)
    groups=[ms for key,ms in state['groups'].items() if len(ms)>1 and key not in state['conflicts']]
    return dict(current_chapter=chapter, index=[dict(id=k,content=r['content']) for k,r in visible.items()],
                confirmed_groups=groups)


def validate_proposals(data, records, chapter):
    if set(data)!={'links','pending'} or not all(isinstance(data[k],list) for k in data):
        raise ValueError('proposal fields')
    result={'links':[], 'pending':deepcopy(data['pending'])};seen=set()
    def endpoint(e):
        if set(e)!={'material','quote','kind'} or e['material'] not in records or records[e['material']]['chapter']>chapter:
            raise ValueError('endpoint source')
        locs=[l for l in quote_locations(records[e['material']],e['quote']) if l['field']=='content']
        if len(locs)!=1:raise ValueError('endpoint unique content quote')
        return mention(records,e['material'],e['quote'],e['kind'],locs[0])
    for link in data['links']:
        if set(link)!={'left','right','reason'} or not isinstance(link['reason'],str) or not link['reason'].strip():raise ValueError('link fields')
        a,b=endpoint(link['left']),endpoint(link['right'])
        if a['id']==b['id']:raise ValueError('identical endpoints')
        key=tuple(sorted([a['id'],b['id']]))
        if key not in seen:
            result['links'].append(dict(id='p-'+digest(key)[:24],left=a,right=b,reason=link['reason']));seen.add(key)
    for p in data['pending']:
        if set(p)!={'material','quote','question'} or p['material'] not in records or records[p['material']]['chapter']>chapter:
            raise ValueError('pending fields')
        if not p['quote'] or p['quote'] not in records[p['material']]['content'] or not p['question'].strip():raise ValueError('pending source')
    return result


def audit_packet(proposals, records, ledger, chapter):
    state=snapshot(records,ledger);pairs=[];reused=[];ids=set()
    for p in proposals['links']:
        a,b=p['left'],p['right']; ga=state['membership'].get(a['id']);gb=state['membership'].get(b['id'])
        if ga and ga==gb and ga not in state['conflicts']:
            reused.append(p['id']);continue
        focus={a['material'],b['material']}
        context={k for key in focus for k,r in records.items() if r['chapter']<=chapter
                 and r['chapter']==records[key]['chapter'] and abs(r['position']-records[key]['position'])==1}
        allowed=sorted(focus|context);ids.update(allowed)
        pairs.append(dict(id=p['id'],left=a,right=b,allowed=allowed,context=sorted(context-focus)))
    originals={k:dict(content=records[k]['content'],evidence=deepcopy(records[k]['evidence']),scene=deepcopy(records[k]['scene_context'])) for k in sorted(ids)}
    # Proposal reason deliberately not delivered to independent audit.
    return dict(pairs=pairs, originals=originals),reused


def partition_proposals(data, records, chapter):
    if set(data)!={'links','pending'} or not all(isinstance(data[k],list) for k in data):raise ValueError('proposal envelope')
    result=dict(links=[],pending=[],rejected=[]);seen=set()
    for field in ('links','pending'):
        for row in data[field]:
            try:
                one=validate_proposals({field:[row],('pending' if field=='links' else 'links'):[]},records,chapter)
                for item in one[field]:
                    key=digest(item)
                    if key not in seen:result[field].append(item);seen.add(key)
            except (ValueError,KeyError,TypeError,AttributeError) as e:
                result['rejected'].append(dict(stage='proposal',error=str(e),raw=row))
    return result


def validate_audit(data, packet):
    if set(data)!={'reviews'} or not isinstance(data['reviews'],list):raise ValueError('audit fields')
    data=deepcopy(data)
    # No requested retrieval is an empty operation list, not a semantic decision.
    for r in data['reviews']:
        r.setdefault('needed',[])
    pairs={p['id']:p for p in packet['pairs']};seen=set()
    for r in data['reviews']:
        if set(r)!={'pair','left','right','relation','basis','reason','needed'} or r['pair'] not in pairs or r['pair'] in seen:raise ValueError('audit coverage')
        seen.add(r['pair'])
        if r['relation'] not in {'same','different','unknown'} or not isinstance(r['reason'],str) or not r['reason'].strip():raise ValueError('audit relation')
        # A batched audit can cite shared originals actually delivered for another pair.
        if not isinstance(r['basis'],list) or not r['basis'] or any(k not in packet['originals'] for k in r['basis']):raise ValueError('audit basis')
        if not isinstance(r['needed'],list) or any(not isinstance(s,str) or not s.strip() for s in r['needed']) or (r['relation']!='unknown' and r['needed']):raise ValueError('audit needed')
        for side in ('left','right'):
            e=r[side]; expected=pairs[r['pair']][side]['material']
            if set(e)!={'material','quote','kind'} or e['material']!=expected or e['kind'] not in {'person','object','event'}:raise ValueError('audit endpoint')
            text=packet['originals'][expected]['content'];q=e['quote']
            if not isinstance(q,str) or not q or sum(text.startswith(q,i) for i in range(len(text)))!=1:raise ValueError('audit exact span')
        if r['relation']=='same' and r['left']['kind']!=r['right']['kind']:raise ValueError('same endpoint kind')
    if seen!=set(pairs):raise ValueError('audit missing pair')
    return deepcopy(data)


def accept_reviews(data, packet, records, ledger, reviewer):
    accepted_ids={r['pair'] for r in data['reviews']}
    subset={**packet,'pairs':[p for p in packet['pairs'] if p['id'] in accepted_ids]}
    validate_audit({'reviews':data['reviews']},subset)
    result=deepcopy(ledger);pairs={p['id']:p for p in packet['pairs']}
    for r in data['reviews']:
        p=pairs[r['pair']]
        ends=[]
        for side in ('left','right'):
            e=r[side];loc=next(l for l in quote_locations(records[e['material']],e['quote']) if l['field']=='content')
            ends.append(mention(records,e['material'],e['quote'],e['kind'],loc))
        # Cross-type rejection remains audited but cannot create an identity group.
        if ends[0]['kind']!=ends[1]['kind'] or ends[0]['id']==ends[1]['id']:continue
        d=decision(*ends,r['relation'],r['basis'],records,reviewer)
        d['audit']=deepcopy(r)
        if not any(e.get('id')==d['id'] for e in result):result.append(d)
    return result


def partition_audit(data, packet):
    """Quarantine malformed individual judgments; never invent their replacements."""
    if set(data)!={'reviews'} or not isinstance(data['reviews'],list):raise ValueError('audit envelope')
    valid=[];rejected=[];known={p['id'] for p in packet['pairs']}
    for p in packet['pairs']:
        rows=[r for r in data['reviews'] if r.get('pair')==p['id']]
        if len(rows)!=1:
            rejected.append(dict(pair=p['id'],error='missing or duplicated review',raw=rows));continue
        try:
            normalized=validate_audit({'reviews':rows},{**packet,'pairs':[p]})
            valid.extend(normalized['reviews'])
        except (ValueError,KeyError,TypeError,AttributeError) as e:
            rejected.append(dict(pair=p['id'],error=str(e),raw=rows))
    rejected.extend(dict(pair=r.get('pair'),error='unknown pair',raw=r) for r in data['reviews'] if r.get('pair') not in known)
    return dict(reviews=valid,rejected=rejected)
