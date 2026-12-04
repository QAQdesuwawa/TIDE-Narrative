"""Source-grounded knowledge changes attached to existing events, not new events."""
from .perspective import fragment,receipt

SYSTEM = '''你是整理叙事案件的调查员。本轮提取角色知情时间线，侧表挂回已有事件，不重写或再拆客观事件。
输入actors是调查用人物名册，objects是系统级对象标识；这两张表不代表角色知道其中名字。events按输入明确声明的本段顺叙排列；sources是逐字原文。只记录本段有依据的信息取得、身份隐藏或不知情，重点核对如何称呼对方、是否得知真实身份、哪些只在当事人心里。
对每条change，actor是认知持有者，object是认知涉及的对象，at是原文中信息取得/被明确描述的事件ID。原文当时形成知识与后来作者解释身份要区分。渠道channel选heard/seen/read/self/inferred/unspecified；status选known/unknown/explicitly_unaware。known表示角色有这条信息，不表示听到的说法客观为真。明确不知道须有原文证据，缺证据只留未知，不根据隐瞒意图断言所有人完全不知。
delivered仅选该角色实际取得或自己想到的原文片段，用source编号、quote连续原文、occurrence从0开始定位。听众能获得的是说出口的内容，叙述者写出的姓名、叙述说明、别人的心理不能混进听众delivered。proof另引用支撑谁取得信息的原文片段，不会送给角色。names为角色通过这些delivered获得的称呼，必须出现在delivered中；未获得不填。不要用人名册补names。
local_ref是这个角色自己的识别组，例如a1-person1。只有原文支持这个角色认出两次提及为同一对象，才复用它；系统知道同一对象不够。不同角色的local_ref互不传递。source_role用self/other/unspecified标获取来源，不用叙述者真名标给听众。
返回JSON：{"changes":[{"actor":"角色ID","object":"对象ID","local_ref":"角色局部识别组","at":"事件ID","status":"known","channel":"heard","source_role":"other","names":[],"delivered":[{"source":"原文编号","quote":"原文片段","occurrence":0}],"proof":[{"source":"原文编号","quote":"证据片段","occurrence":0}],"reason":"简短原文依据"}]}。没有依据的角色不要补齐记录。unknown/explicitly_unaware的names与delivered留空，原文依据放proof。不要把source片段编号或章节顺序当现实秒数。'''

AUDIT = SYSTEM + '''\n本次是原文独立复核：candidate只是待审提案。逐项核对其持有人、取得时点、取得方式和交付内容是否有原文支持，尤其检查叙述者身份信息有没有被误交给角色。删改不成立项，补原文明确的遗漏，返回完整changes，不照单接受candidate。'''

SYSTEM_V2 = SYSTEM.replace('heard/seen/read/self/inferred/unspecified','heard/said/seen/read/self/inferred/unspecified').replace(
    '返回JSON：', '每项另有utterance字段：话语取{"speaker":"actor ID","addressees":["actor ID"]}，非话语取null。自己说话用said，听别人的话用heard；自我心理用self。双方发言方向按原文保存，听到一句话不改变这句话原来的说话者。逐一检查输入events：人物在心里形成隐瞒、伪装或选择表现方式，也是该人物自己获得/形成的认知，须将相应原文挂到本人，而不是因为听众未获知就删除这段材料。这里仍不据此断言别人明确不知。\n返回JSON：').replace(
    '"source_role":"other","names"','"source_role":"other","utterance":{"speaker":"角色ID","addressees":[]},"names"')
AUDIT_V2 = SYSTEM_V2 + '\n本次对candidate逐条原文审阅，也核对每个输入event中明确写出的本人认知有没有遗漏；返回完整修正后的changes。'

SYSTEM_V3 = SYSTEM_V2.replace('输入actors是调查用人物名册，objects是系统级对象标识；这两张表不代表角色知道其中名字。',
    '输入entities是唯一人物实体注册表，actor、object、utterance.speaker和addressees均引用这同一张表的ID。actor表示谁持有信息，object表示信息涉及谁；同一个人不因字段不同换编号。注册表中的名字仅供调查整理，不表示角色知道那些名字。')
AUDIT_V3 = SYSTEM_V3 + '\n本次对candidate逐条按原文独立核对；修正不成立项，保留原文明确的知识形成时点。返回完整changes。'


def build_entity_packet(records,ids,entities,clock,recognition_scope):
    legacy=build_packet(records,ids,entities,entities)
    del legacy['actors'];del legacy['objects']
    return dict(legacy,entities=entities,clock=clock,recognition_scope=recognition_scope,schema='knowledge-entities-v3')


def build_packet(records, ids, actors, objects):
    sources={};events=[]
    for mid in ids:
        src=[]
        for i,e in enumerate(records[mid]['evidence']):
            key=f'{mid}:e{i}';src.append(key)
            sources[key]=dict(material=mid,field=f'evidence:{i}',text=e['原文'])
        events.append(dict(id=mid,sources=src))
    return dict(actors=actors,objects=objects,events=events,sources=sources,
                order='this selected continuous passage is chronological; positions are cuts, not seconds')


def parse(data,packet,records,reviewer):
    if set(data)!={'changes'} or not isinstance(data['changes'],list):raise ValueError('knowledge envelope')
    order={e['id']:i for i,e in enumerate(packet['events'])};out=[];raw=[]
    actors=packet['entities'] if 'entities' in packet else packet['actors']
    objects=packet['entities'] if 'entities' in packet else packet['objects']
    def locate(r):
        if set(r)!={'source','quote','occurrence'} or r['source'] not in packet['sources']:raise ValueError('knowledge source')
        s=packet['sources'][r['source']];q=r['quote'];n=r['occurrence']
        if not isinstance(q,str) or not q or type(n)is not int or n<0:raise ValueError('knowledge quote')
        positions=[i for i in range(len(s['text'])) if s['text'].startswith(q,i)]
        if n>=len(positions):raise ValueError('knowledge exact quote')
        return fragment(records,s['material'],s['field'],positions[n],positions[n]+len(q))
    for c in data['changes']:
        fields={'actor','object','local_ref','at','status','channel','source_role','names','delivered','proof','reason'}
        if set(c) not in (fields,fields|{'utterance'}):raise ValueError('knowledge fields')
        if c['actor'] not in actors or c['object'] not in objects or c['at'] not in order:raise ValueError('knowledge ids')
        if not isinstance(c['local_ref'],str) or not c['local_ref'] or not c['reason'].strip():raise ValueError('local recognition')
        if c['channel'] not in {'heard','said','seen','read','self','inferred','unspecified'} or c['source_role'] not in {'self','other','unspecified'}:raise ValueError('channel')
        utterance=c.get('utterance')
        if utterance is not None:
            if set(utterance)!={'speaker','addressees'} or utterance['speaker'] not in actors or any(a not in actors for a in utterance['addressees']):raise ValueError('speech participants')
            if c['channel']=='said' and utterance['speaker']!=c['actor']:raise ValueError('said actor mismatch')
            if c['channel']=='heard' and utterance['speaker']==c['actor']:raise ValueError('heard own speech')
        if c['status']!='known' and (c['names'] or c['delivered']):raise ValueError('unknown cannot deliver')
        ds=[locate(r) for r in c['delivered']];ps=[locate(r) for r in c['proof']]
        if c['status']=='known' and not ds:raise ValueError('known missing content')
        if any(order[f['material']]>order[c['at']] for f in ds+ps):raise ValueError('future knowledge support')
        clock=packet.get('clock','meeting-excerpt-v1')
        scope=packet.get('recognition_scope',clock)
        row=receipt(records,c['actor'],c['object'],clock,order[c['at']],c['names'],ds,ps,
                    dict(channel=c['channel'],source=c['source_role']),reviewer,c['status'],scope+':'+c['actor']+':'+c['local_ref'])
        row['event']=c['at'];row['reason_private']=c['reason'];out.append(row);raw.append(c)
        if utterance is not None:
            row['speech_roles']=dict(speaker_is_self=utterance['speaker']==c['actor'],addressee_includes_self=c['actor'] in utterance['addressees'])
    return dict(changes=raw,receipts=out)
