"""Syntactic attachment is not a grant of access to attached semantics."""
from copy import deepcopy
from . import bound_actions as old

SYSTEM='''你是分析叙事材料的调查员。输入是作者写的小说，不是全体角色共同收到的消息。你只整理原文支持的行为、内容归属及依附关系；下一步才判断各角色实际获得哪部分。

先按完整经历组织experience，再识别其中的核心行为或状态action。粒度由含义决定，不按词数、标点或句子数机械拆分。一个行为的方式、程度、否定、时间修饰随该行为保存，不另造独立经历；表达另一项行为的成分才另建action。相同过程的重复措辞可共用action及多段依据，不能靠删细节实现合并。

语法帮助确定依附，语义决定内容范围。主语宾语涉及的主体、对象、接收者放participants；谓语对应行为或状态。定语通常描述名词，状语修饰谓语，补语补充结果、程度等。语法成分不是词性，短语或分句也能起修饰作用；不要把所有状语都当成可感知的方式，也不要为每个形容词建行为。不要求逐字句法分析，syntax不明确可以未定。

modifiers.function=description：依附本行为的描述，保留有意义的方式、程度、否定及时间；同一连续修饰可整体保留。channel标其语义性质，不标谁已获知。target明确修饰本行为还是某个实体：定语须绑定被描述实体，不能默认动作主体；未定则null。perception区分auditory/visual/internal/unestablished，只有原文支持声音性质才标auditory，不从speech继承。
modifiers.function=action_reference：该成分表达另一个已记录的行为，通过action_ref连接，不复制那项行为到描述里。它可以在语法上作状语，但语义上仍是另一行为。原文明确的同时、先后等联系可在text保留；没有联系依据就不强造连接。

每个action分别绑定cue（哪些原词支持这项行为）和content_spans（该行为说出、想到或叙述的内容）。引导词与上下文确定归属，冒号引号帮助定位。只有思考过程而没有思想内容时，content_spans=[]；不能用邻近话语补出思想。直接引语按连续原文片段引用，被叙述隔开的原话用多个片段，文字不重写。外部动作一般以谓语和参与者表达，不需再复制一句含人名的叙述。

channel的speech是说出的内容，internal是内在过程或内容，external是外显动作、表现，narration是作者背景说明，unresolved是性质未确定。作者写出的外显行为仍是external，不因作者叙述就变背景。人物声称或猜测不升级为事实；scope保存谁作陈述及其态度，parent可指外层说话/思想。修饰对谁可获取与它依附谁是两回事，第一步不填获知者。

实体ID复用输入entities。participants记录原文称呼与实体绑定；系统真名不等于角色知道姓名。谓语与描述不重复人名，必要的实体引用写{{实体ID}}；引语原话不改称呼。name_uses仅记录话语中实际使用的称呼及其指向，未确定对象可null；作者的称呼目录不能直接变成角色知识。结合所给连续原文理解回应，不凭单句固定指代。

输出JSON：{experiences:[{id:"g1",actions:[{id:"r1",predicate:"核心行为或状态",cue:[{source:"u编号",quote:"原文连续片段"}],participants:[{role:"主体/对象/接收者/其他角色",entity:"既有实体ID或null",mention:"原文称呼"}],modifiers:[{text:"描述或行为间关系",target:{kind:"action/entity",id:"被修饰的行为或实体ID"},perception:"auditory/visual/internal/unestablished",syntax:"定语/状语/补语/其他/未定",function:"description/action_reference",action_ref:"另一行为ID或null",channel:"internal/external/narration/unresolved",evidence:[{source:"u编号",quote:"连续原文"}]}],channel:"speech/internal/external/narration/unresolved",content_spans:[{source:"u编号",quote:"连续原文内容"}],scope:{source:"narrator或实体ID或unknown",parent:null,stance:"asserted/uncertain/denied/unestablished"},name_uses:[{label:"原话称呼",entity:"实体ID或null",use:"self_designation/address/reference"}],unresolved:[]}]}]}。
description的action_ref为null；action_reference引用本次已有行为ID。编号仅作引用，不制造时间因果。未定项留在对应局部，原文信息保留；不补动机或思想内容。只输出材料，不输出推理说明。'''
ACQUISITION='''你是核对角色获取范围的调查员。第一步已经整理行为及内容，原文与analysis_context供你核对，不是角色读到的文本。实体目录、系统真名、语法连接和分析未定说明不能直接授予角色。
tasks由本地绑定actor及record_ids。每个键只填写self/heard/seen/read/unestablished；不改正文、编号或实体，不重写个人记忆。返回JSON {"person_1":{"记录ID":"获取方式"}}，任务和记录键完整对应输入。
self是本人言行或内心经历，heard是故事内听到话语或有auditory依据的声音描述，seen是故事内看到行为或表现，read是故事内实际阅读；unestablished表示现有材料未建立获取，不表示人物不知道。私人思想不能由他人直接获得；说出的心理自述仍可作为话语被听到，不能因此变成旁人直接知晓内心。
modifier_of表示这段描述附着哪个行为，局部任务不代表独立事件。先理解同一经历及依附，再逐项判断实际获得范围；听到一句话不自动获得所有修饰，也不要因为分成不同记录就忽略同一现场的连续信息。只按已建立的获取选择，不为填满而补感官或知情。
听话对象不等于全部旁听者，依据连续原文核对。保持陈述来源：听到转述不等于见到所述事件。analysis_context中的grammar_links只连接行为，不是获取渠道。姓名与引语由本地按原记录保留，勿另写解释。'''
decode=old.decode

def accept_system(p,d, *, legacy=False):
    if isinstance(d,dict) and set(d)=={'type','experiences'} and d['type']=='json_object':
        d={ 'experiences':d['experiences'] }
    clean=deepcopy(d);links=[];pending=[];attachments={};allids={a['id'] for g in d['experiences'] for a in g['actions']}
    for g in clean['experiences']:
        extra=[]
        for a in g['actions']:
            # Analysis-only notes may carry a syntax label. Retain full originals
            # above; the legacy transport consumes their text, never character cards.
            a['unresolved']=[n['text'] if isinstance(n,dict) and set(n)=={'text','syntax'} and isinstance(n['text'],str) else n for n in a['unresolved']]
            mods=a['modifiers'];a['modifiers']=[]
            for i,m in enumerate(mods):
                mid=a['id']+'~m'+str(i+1)
                if legacy:
                    pending.append(dict(id=mid,action=a['id'],original=deepcopy(m),reason='missing semantic acquisition binding'));continue
                required={'text','syntax','function','action_ref','channel','evidence'}
                if not required<=set(m) or set(m)-required-{'target','perception'}: raise ValueError('modifier contract')
                if m['syntax'] not in {'定语','状语','补语','其他','未定'} or m['channel'] not in {'internal','external','narration','unresolved'}: raise ValueError('modifier type')
                sources={u['id']:u['text'] for u in p['units']}
                if not m['evidence'] or any(set(e)!={'source','quote'} or e['source'] not in sources or old.locate(sources[e['source']],e['quote'])['status']!='located' for e in m['evidence']):
                    pending.append(dict(id=mid,action=a['id'],original=deepcopy(m),reason='modifier evidence not located'));continue
                if m['function']=='action_reference':
                    if m['action_ref'] not in allids or m['action_ref']==a['id']: raise ValueError('action reference')
                    # Validate evidence without granting access to referenced action.
                    sources={u['id']:u['text'] for u in p['units']}
                    for e in m['evidence']:
                        if e['source'] not in sources or old.locate(sources[e['source']],e['quote'])['status']!='located': raise ValueError('relation evidence')
                    links.append(dict(owner=a['id'],**deepcopy(m)));continue
                if m['function']!='description' or m['action_ref'] is not None: raise ValueError('description reference')
                target=m.get('target')
                if target is None and m['syntax'] in {'定语','其他','未定'}:
                    pending.append(dict(id=mid,action=a['id'],original=deepcopy(m),reason='modifier target unestablished'));continue
                if target is None: target={'kind':'action','id':a['id']}
                if not isinstance(target,dict) or set(target)!={'kind','id'}: raise ValueError('modifier target')
                if target['kind']=='entity':
                    if target['id'] not in {e['id'] for e in p['entities']}: raise ValueError('modifier entity target')
                    participants=[dict(role='主体',entity=target['id'],mention='')]
                elif target=={'kind':'action','id':a['id']}:
                    participants=[deepcopy(x) for x in a['participants'] if x['role']=='主体']
                else: raise ValueError('modifier action target')
                perception=m.get('perception','unestablished')
                if perception not in {'auditory','visual','internal','unestablished'}: raise ValueError('perception')
                if perception=='auditory' and m['channel']!='external': raise ValueError('auditory private modifier')
                if mid in allids: raise ValueError('generated id collision')
                extra.append(dict(id=mid,predicate=m['text'],cue=m['evidence'],participants=participants,modifiers=[],channel=m['channel'],content_spans=[],scope=deepcopy(a['scope']),name_uses=[],unresolved=[]))
                attachments[mid]=dict(action=a['id'],syntax=m['syntax'],target=target,perception=perception)
        g['actions'].extend(extra)
    s=old.accept_system(p,clean)
    s.update(schema='grammar-actions-v1',grammar_links=links,pending_modifiers=pending,attachments=attachments,original_experiences=deepcopy(d['experiences']))
    return s

def acquisition_packet(s):
    p=old.acquisition_packet(s)
    for rid,attachment in s['attachments'].items():
        if rid in p['records']:
            p['records'][rid]['modifier_of']=deepcopy(attachment)
            p['records'][rid]['perception']=attachment['perception']
    p['analysis_context'].update(grammar_links=deepcopy(s['grammar_links']),pending_modifiers=deepcopy(s['pending_modifiers']),attachments=deepcopy(s['attachments']))
    return p

def accept_acquisition(p,d):
    r=old.accept_acquisition(p,d)
    for cards in r['cards'].values():
        for c in cards:
            attachment=p['analysis_context']['attachments'].get(c['record'])
            if attachment:c['modifier_of']=deepcopy(attachment)
    r['pending_modifiers']=deepcopy(p['analysis_context']['pending_modifiers'])
    return r
