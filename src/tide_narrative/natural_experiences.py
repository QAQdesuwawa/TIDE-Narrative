"""Whole experiences with recipient-specific content, not mandatory fine classes."""
from copy import deepcopy
from . import grammar_actions as transport

SYSTEM='''你是整理小说经历的调查员。保留作者表达的事情与人物言行，不改写成客观全知事实，也不直接编人物记忆。entities是已确认系统身份，复用ID，不代表角色知道真名。
以完整经历组织experiences，其中actions是有意义的表达或行为，不要求一个动词一条。没有具体思想内容的思索着说话可以是一条speech，不必另造空思想记录；没有说出口的明确思想、与话语不同的思想内容单独保留internal。只思索未说话也可记录internal且内容为空。绝不从说出口的话反推具体思想。
修饰保留为原行为附带描述，连续方式、程度等可整体保留，不要求把内心轻松与语气轻松裁成唯一类别，也不为每个词造事件。syntax只帮助说明依附，可未定。target绑定被描述的行为或实体，尤其定语不能误绑到动作主体。没有足够依据则target=null。描述不填感官类别和获知者，第二步结合原文判断可交付部分；原文含混就保留含混，不补原因。动作前后的语气、神态、动作可同一经历保留，重要反馈先后不颠倒。
predicate概括这段行为，供系统分析，不等于旁人获得了整个描述。cue引用原文支持，content_spans只保存实际话语、明确思想内容或背景内容。speech的引语原文保持，叙述插入隔开的引语用多个连续片段，不拼写新台词。自述的思想首先是说过的内容，不另外推成已证实内心。外部行为可content_spans=[]。
scope.source是谁陈述该材料，stance保留断言/不确定/否认/未定；parent可指外层话语或思想，人物说某事不等于某事发生。narration用于作者背景说明，external用于外部行为和表现，internal用于内部过程或思想，speech用于实际话语，unresolved用于内容性质未定。作者提到过往及背景也保留，不全变成当前状态。
participants区分主体、对象、接收者，结合当前连续问答判断指代。mention保存原文指称，没有则null。谓语和修饰不写系统姓名，需指人时用{{实体ID}}；引语中的称呼保持。name_uses标原话称呼所指实体，姓名/称号可指已有实体，不另造人物；没有把握则null。未定说明是分析资料，不进入人物记忆。
只返回JSON {experiences:[{id:"g1",actions:[{id:"r1",predicate:"完整的行为描述",cue:[{source:"u编号",quote:"连续原文"}],participants:[{role:"主体/对象/接收者/其他角色",entity:"实体ID或null",mention:"原文指称或null"}],modifiers:[{text:"保义描述",target:{kind:"action/entity",id:"所属行为或实体ID"},syntax:"定语/状语/补语/其他/未定",evidence:[{source:"u编号",quote:"连续原文"}]}],channel:"speech/internal/external/narration/unresolved",content_spans:[{source:"u编号",quote:"连续原文内容"}],scope:{source:"narrator或实体ID或unknown",parent:null,stance:"asserted/uncertain/denied/unestablished"},name_uses:[{label:"原话称呼",entity:"实体ID或null",use:"self_designation/address/reference"}],unresolved:[]}]}]}。target无法确定可null。编号不代表时间。保留有意义细节，不补思想，不输出推理。'''

ACQUISITION='''模型担任故事外的调查员，不扮演任何人物。任务是核对每个指定角色获得了哪些记录，不重写内容。
每个tasks项的actor是当前待核对的角色ID，record_ids是待核对的材料ID。person_1等任务键只是本地编号，不是叙述人称。逐个任务独立判断，切换任务时以新actor为准。
每条record.subject是材料中发出行为、话语、思想的角色ID；状态描述则是该状态所属的角色ID。record.addressees是话语接收者，targets是行为涉及的对象；这些角色不自动成为record.subject。scope.source是陈述来源，也不替代行为主体。
subject_record_ids由本地比较当前task.actor和record.subject得到，只表示两ID相等，不表示这些材料已经可交付，也不证明思想或陈述为客观事实。
按任务与记录原键返回JSON {"person_1":{"记录ID":"subject/heard/seen/read/unestablished"}}，各键完整一次。各选项始终以当前task.actor为参照：
subject：该角色是记录的行为发出者、思想持有者或状态承受者，且原文支持这段内容；只能用于subject_record_ids中的记录。它不泛指参与、在场或与此事有关。
heard：该角色听到记录中的话语或声音描述。别人对该角色说话，即使是直接提问，仍是heard，不是subject。
seen：该角色看见记录中的行为或表现。
read：该角色在故事内实际阅读相关内容。
unestablished：当前材料没有建立该角色的获取方式，不表示该角色不知道。
引语中的我、你按原说话者及听话对象理解，不指调查员，也不因任务切换而改指task.actor。analysis_context仅供分析，不是任何角色收到的文本。系统实体及原文真名不等于角色知情。
speech的交付只包含实际原话；predicate可能概括完整经历，不随旁听交付。比如系统描述包含思索过程，不表示听话者获知思想。internal不直接给旁人，心理自述作为话语可以听到，不据此确认真实内心。
kind=description是附着描述，第一步没有强判心理或感官，结合原文判断task.actor获得它的依据。方式和程度可以作为外显描述，不能把它升级成确定内心原因。若描述确实是未外露思想就不授予其他角色；若材料不清楚留unestablished。主话语被听到不自动授予全部描述，反过来也不必因语义分类模糊丢掉可感知的语气。描述的modifier_of只表示依附，不表示获知。
依据连续交流判断旁听、语气和表现；不是模型能读到就角色read。保持来源，听同伴说不等于目击。只选择原记录，不填新称呼、不重写正文。'''
decode=transport.decode

def accept_system(p,d, *, legacy=False):
    original=deepcopy(d)
    if set(d)=={'type','experiences'} and d['type']=='json_object':d={'experiences':d['experiences']}
    clean=deepcopy(d);notes=[]
    # Accept per-experience IDs without conflating identically named actions.
    counts={}
    for g in clean['experiences']:
        local=[a['id'] for a in g['actions']]
        if len(set(local))!=len(local):raise ValueError('duplicate action within experience')
        for rid in local:counts[rid]=counts.get(rid,0)+1
    bindings={(g['id'],a['id']):(g['id']+'/'+a['id'] if counts[a['id']]>1 else a['id']) for g in clean['experiences'] for a in g['actions']}
    def resolve(group,rid):
        if (group,rid) in bindings:return bindings[group,rid]
        matches=[v for (g,k),v in bindings.items() if k==rid or v==rid]
        if len(set(matches))!=1:raise ValueError('ambiguous action reference')
        return matches[0]
    for g in clean['experiences']:
        for a in g['actions']:
            a['id']=bindings[g['id'],a['id']]
            if a['scope']['parent'] is not None:a['scope']['parent']=resolve(g['id'],a['scope']['parent'])
            # Analysis notes are not delivered. Keep their full shape in originals.
            a['unresolved']=[n['text'] if isinstance(n,dict) and isinstance(n.get('text'),str) else n for n in a.get('unresolved',[])]
            for person in a['participants']:
                if person['mention'] is None:person['mention']=''
            for i,m in enumerate(a['modifiers']):
                if not legacy and set(m)!={'text','target','syntax','evidence'}:raise ValueError('natural description fields')
                if legacy:notes.append(dict(action=a['id'],index=i,original=deepcopy(m)))
                if m.get('target') and m['target']['kind']=='action':m['target']['id']=resolve(g['id'],m['target']['id'])
                # This adapter uses external only as the legacy record container.
                # Its acquisition packet explicitly calls these unclassified descriptions.
                m.update(function='description',action_ref=None,channel='external',perception='unestablished')
    s=transport.accept_system(p,clean)
    s.update(schema='natural-experiences-v1',original_experiences=original['experiences'],legacy_analysis_annotations=notes,local_id_bindings=[dict(experience=g,local=k,bound=v) for (g,k),v in bindings.items()])
    return s

def acquisition_packet(s):
    p=transport.acquisition_packet(s)
    for rid,r in p['records'].items():
        if rid in s['attachments']:
            r['kind']='description'
            r['perceptual_description']=True
    # Avoid repeating full source and records in several analysis views.
    # Local projection needs these structures, so retain them in packet for replay.
    return p

def accept_acquisition(p,d, *, legacy=False):
    if not legacy:
        if isinstance(d,dict) and set(d)=={'type','tasks'} and d['type']=='json_object':d=d['tasks']
        if isinstance(d,dict) and set(d)=={'tasks'}:d=d['tasks']
        if not isinstance(d,dict):raise ValueError('acquisition decisions')
        translated={}
        for key,row in d.items():
            if not isinstance(row,dict):raise ValueError('record decisions')
            translated[key]={}
            for rid,mode in row.items():
                if mode not in {'subject','heard','seen','read','unestablished'}:raise ValueError('explicit actor acquisition mode')
                translated[key][rid]='self' if mode=='subject' else mode
        d=translated
    result=transport.accept_acquisition(p,d)
    for actor,cards in result['cards'].items():
        for c in cards:
            if c['kind']=='speech':
                c.pop('semantics',None)  # Only actual utterance content is received.
    experiences={}
    for actor,cards in result['cards'].items():
        groups={}
        for c in cards:
            group=groups.setdefault(c['group'],{'items':[],'descriptions':[]})
            group['descriptions' if c.get('modifier_of') else 'items'].append(deepcopy(c))
        experiences[actor]=groups
    result['character_experiences']=experiences
    return result

def model_packet(p):
    """Read-only model view; source once, delivery records once, no hidden new evidence."""
    tasks=deepcopy(p['tasks'])
    for task in tasks.values():
        task['subject_record_ids']=[rid for rid in task['record_ids'] if p['records'][rid]['subject']==task['actor']]
    return dict(tasks=tasks,records=p['records'],experiences=p['experiences'],analysis_context=dict(source_texts=p['analysis_context']['source_texts'],narrator_records=p['analysis_context']['narrator_records']))
