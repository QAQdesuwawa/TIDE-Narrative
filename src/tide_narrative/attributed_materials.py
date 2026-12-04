"""Attributed records first; character acquisition selects records, never rewrites them."""
from copy import deepcopy
from .quote_locator import locate

SYSTEM='''你是案件材料调查员，把所给连续叙事整理成带来源的记录。entities是已经确认的系统实体映射，直接复用。它只用于定位人，不表示其他人知道其名字。
此步整理发生了什么、谁说/想了什么及说给谁，不写任何角色版记忆。按完整经历组织，相关话语、神态、心理可共享group，不需合成一段混合正文。来源的叙述者、人物话语和人物心理不是同一种证明；说过某事不等于某事成立。
返回JSON {records:[{id:"r1",group:"g1",kind:"speech/action/expression/thought/affect/background",subject:"既有实体ID或null",addressees:["明确说给谁的实体ID"],content:"话语逐字原话；其他类型保义谓语描述",evidence:[{source:"u编号",quote:"原文依据"}],name_uses:[{label:"原话中实际出现的称呼",entity:"既有实体ID",use:"self_designation/address/reference"}]}]}。
speech.content是原文中实际说出的连续原话，不含叙述者插入、不替换原话里的称呼。同一段话被叙述插入打断时可拆为两条speech，仍用同一group。subject是说话者；addressees是原文支持的听话对象，不等于全部听见者，不明就[]。其他类型addressees=[]、name_uses=[]；subject是做动作/产生心理的人，不明null。content不重复主语真名，主语由subject表示；涉及其他人的身份若没有安全表达可留原文描述，不猜姓名。
name_uses只记录本句实际使用某称呼指向谁，是有来源的称呼使用事件，不把标签目录复制过来，也不判断谁已经知道。没用称呼则[]。作者对塔罗牌、身份等的介绍是background，不能混成话语。证据含真名可保留原样，个人交付不复制证据全文。
时间沿所给原文表述保存，不新增秒数，不凭编号推全局因果。此处group只组织同段经历。只交付JSON。'''

ACQUISITION='''你只核对各角色从这些已归属记录实际获得哪些内容，不重新写内容、不改指代、不重建实体、不填姓名。每条记录的subject已由第一步绑定，addressees仅表示说给谁，不排斥有依据的旁听。原文与证据用于核对获取关系，作者知道不代表角色知道。
返回JSON，以tasks键为顶层，每个值是与records完全等长、同顺序的字符串数组；每个位置选 self/heard/seen/read/unestablished。这不是补全所有人都知情：未建立获取选unestablished，意思是本材料未确认，绝不表示角色不知道。
自己说、做、想、感受选self；实际听到的别人的话选heard；实际看到的动作/表情选seen；读到内容选read。不能听见他人内心；背景的作者介绍不能直接授予角色。结合连续原文判断现场交流的实际旁听，不机械地只给直接收件人。无需生成任何解释、原话、称呼列表；本地按你选中的记录保留原内容与其中称呼使用。'''

def accept_system(p,d):
    if set(d)!={'records'} or not isinstance(d['records'],list):raise ValueError('records contract')
    ids={e['id'] for e in p['entities']};sources={u['id']:u['text'] for u in p['units']};out=[];seen=set()
    for r in d['records']:
        if set(r)!={'id','group','kind','subject','addressees','content','evidence','name_uses'}:raise ValueError('record fields')
        if not isinstance(r['id'],str) or not r['id'] or r['id'] in seen:raise ValueError('record id')
        seen.add(r['id'])
        if r['kind'] not in {'speech','action','expression','thought','affect','background'} or r['subject'] not in ids|{None}:raise ValueError('record binding')
        if not isinstance(r['group'],str) or not r['group'] or not isinstance(r['content'],str) or not r['content'].strip():raise ValueError('record content')
        if not isinstance(r['addressees'],list) or any(x not in ids for x in r['addressees']):raise ValueError('addressee')
        if not isinstance(r['evidence'],list) or not r['evidence']:raise ValueError('evidence')
        refs=[]
        for e in r['evidence']:
            if set(e)!={'source','quote'} or e['source'] not in sources:raise ValueError('evidence source')
            hit=locate(sources[e['source']],e['quote'])
            if hit['status']!='located':raise ValueError('evidence location')
            refs.append(dict(source=e['source'],spans=hit['spans']))
        if r['kind']=='speech' and not any(r['content'] in e['quote'] for e in r['evidence']):raise ValueError('speech not verbatim')
        if not isinstance(r['name_uses'],list):raise ValueError('name uses')
        if r['kind']!='speech' and (r['name_uses'] or r['addressees']):raise ValueError('non speech delivery')
        for n in r['name_uses']:
            if set(n)!={'label','entity','use'} or n['entity'] not in ids or n['use'] not in {'self_designation','address','reference'} or not isinstance(n['label'],str) or not n['label'] or n['label'] not in r['content']:raise ValueError('name use')
        out.append(dict(**deepcopy(r),source_refs=refs))
    return dict(schema='attributed-materials-v3',records=out,entities=deepcopy(p['entities']),sources=deepcopy(p['units']))

def acquisition_packet(system):
    return dict(tasks={f'person_{i+1}':e['id'] for i,e in enumerate(system['entities'])},records=deepcopy(system['records']),sources=deepcopy(system['sources']))

def accept_acquisition(p,d):
    if isinstance(d,dict) and set(d)=={'tasks'}:d=d['tasks']
    if not isinstance(d,dict) or set(d)!=set(p['tasks']):raise ValueError('tasks')
    cards={};names=[];unknown={}
    for slot,modes in d.items():
        if not isinstance(modes,list) or len(modes)!=len(p['records']):raise ValueError('record coverage')
        actor=p['tasks'][slot];cards[actor]=[];unknown[actor]=[]
        for r,mode in zip(p['records'],modes):
            if mode not in {'self','heard','seen','read','unestablished'}:raise ValueError('mode')
            if mode=='unestablished':unknown[actor].append(r['id']);continue
            # These are record-contract contradictions, not semantic name matching.
            if mode=='self' and actor!=r['subject']:raise ValueError('self subject mismatch')
            # Affect can be described as an observable tone/expression; its visibility
            # is a semantic acquisition decision, not implied by the category alone.
            if r['kind']=='background' or (r['kind']=='thought' and mode!='self'):raise ValueError('private/background acquisition')
            if mode=='heard' and r['kind']!='speech' and r.get('perception')!='auditory' and not (r['kind']=='description' and r.get('perceptual_description') is True):raise ValueError('heard without auditory evidence')
            cards[actor].append(dict(record=r['id'],group=r['group'],kind=r['kind'],subject=r['subject'],addressees=deepcopy(r['addressees']),mode=mode,content=r['content'],source_refs=deepcopy(r['source_refs'])))
            for n in r['name_uses']:
                names.append(dict(actor=actor,entity=n['entity'],label=n['label'],at=r['id'],mode=mode,use=n['use'],status='observed_name_use',source_refs=deepcopy(r['source_refs'])))
    return dict(schema='character-record-acquisition-v3',status='candidate',cards=cards,name_observations=names,unestablished=unknown)
