"""Incremental chapter materialization: source-backed state, no desktop imports."""
from copy import deepcopy
from .scene_material import SYSTEM as CLEAN, VERSION, parse_scene
from .pipeline import digest

SYSTEM_V1 = CLEAN.replace('此时不建立事件层级、时间线或因果链，不求精确时刻。编号只作引用。', '材料不建父子事件，不求精确时刻。时间连接由本次timeline增量表达。') + '''
本次不是从零处理：progress是此前已处理段落的进度，pending是尚未解释的散块。接续时核对其materials的原文；archive只是跨缺失章节取回的候选，不代表上一天，不代表任何角色知道。
在同一次整理中直接衔接时间：一章可有多条场景线，按原文决定接哪个末端；末尾叙述不一定故事时间最晚。当前回忆和被回忆的旧事分清。第二天等相对时间先找本地叙述参照，缺章不能跨越接成次日。编号是稳定身份，不是日期或自动先后。
返回外层JSON {"material":上述scenes/materials对象,"timeline":{"nodes":[{"id":"n1","materials":["m1"],"description":"本时间段的实际末态与地点人物"}],"edges":[{"from":"已有T编号或n1","to":"n2","relation":"before或continues","evidence":["m1"],"reason":"原文依据"}],"pending":[{"id":"p1","refs":["m1"],"question":"待定位或解释的实际缺口"}],"resolved":[{"id":"已有U编号","refs":["m1"],"reason":"本章明确回答了什么"}],"callbacks":[{"from":"历史材料ID","to":"m1","relation":"recalls或clarifies","reason":"确指同事的依据"}]}}。
同一时间段可容纳多条材料，不按每个动作另建节点。每条本章材料归一个节点；无法定位也给独立节点并留pending，不强行接线。edges只表示明确先后或同一过程接续，不等于因果。callbacks是提及回指，不代表事件时间先后或角色已经知道。pending未解决会由本地自动保留，不用重复抄写；resolved只能引用本次传来的pending并有本章依据。旧节点/材料不可重写。无操作用空数组。不要输出schema，系统在本地加版本。
'''

PROMPT_VERSION = 'streaming-v2'
SYSTEM = r'''你是一名做案件分析的调查员，按章节整理叙事原文，为下一章留下可接续的材料和时间进度。你记录文本表达的事情，不续写、不补全真相。一次完成本章整理与接续，直接交付下述唯一JSON对象。

输入的职责：
units是本章原文单元，编号只定位出处，不是事件边界。progress是之前模型已整理的时间节点和关系，frontier是尚无已知后继的末端，不表示它们同时发生或同样可信；它们仍可待核对。materials提供这些进度和未解项的原文依据。pending每项question是一个具体未解问题，id保持不变。archive是取回的旧材料候选；材料出现在哪一章、被取回到本轮，都不表示事情发生在本章，也不表示角色知道。gap_before表示是否跳过章节。旧编号复用，本章临时编号由本地换成稳定编号。

材料整理：
洗去文学修辞，保留人物心理、动作（含神态）、话语及必要的环境/书面内容。连贯表达可放一起，不按每个表情拆分。写清谁做、想、说了什么，以及信息来自谁；“他猜测”仍是猜测，“甲说自己看见”仍是甲的说法。原文没有说明的保持未说明。sources引用units，不从旧摘要重写本章原文。
scenes表示材料主述事情所在的背景，时间地点人物能明确到哪里就写到哪里。记录“某人此刻读信/回想”时，主述事情在当前；单独记录信里或回忆里的旧事时，主述事情在旧时，保留书面/回忆来源，不能仅因现在被读到就归当前现场。若一句同时跨这两个时刻且影响连接，按这两个内容分别记录并保留出处；不额外推演心理或动作。

时间接续：
nodes将本章主述事情归到相应时间段。每条材料归一个节点；同场连贯互动可同段，不逐动作建节点。当前阅读、回忆与其所述旧事可以有不同节点；旧事位置不清就独立保留。节点description明确这一段发生什么、在哪里、哪些人在其中，以及已知时间参照，不把文本出现次序写成发生次序。
先核对本章开头承接progress中的哪段；也可能转入新场景或更早段落。before表示原文支持先发生，continues表示同一过程明确接续；它们不证明因果。“第二天/那时/此前”的参照来自所属叙述段，而非最近编号。两个场景无法确定先后就暂不连接。文本外作者留言仍可记录，注明文本外，不加入人物经历的时间推进。

散块和后文呼应：
pending保留真正影响指代、时间或经过的未解点，用最小必要材料refs说明问题，不把整章都挂到同一个问题。没有回答的旧pending，本地会原样继承，不用重复输出。
resolved是对旧question的结案回答，reason应直接写出已确定的答案与本章依据。对照原问题：本章只是提到同一人物、增加猜测、或解答了另一个问题时，原问题仍保持未解；有用的补充可用callbacks接回原材料，不填resolved。
callbacks的recalls表示原文明示本章人物回想先前同一经历；clarifies表示本章补充或明确了旧材料的同一事项，reason写清补充范围与仍未知部分。读者能对照两段，不等于人物读过两段；同名、同主题本身不是回忆关系。

输出JSON（只此一个外层对象，不另输出schema或核对过程）：
{"material":{"scenes":[{"id":"s1","time":"原文支持的时间或未知","place":"地点或未知","participants":[],"sources":["u0001"]}],"materials":[{"id":"m1","scene":"s1","subjects":[],"kinds":["行为"],"content":"主述事情、主体和来源明确的记录","sources":["u0001"]}]},"timeline":{"nodes":[{"id":"n1","materials":["m1"],"description":"该段发生的事情及时间参照"}],"edges":[{"from":"已有T编号或本章n编号","to":"本章n编号或已有T编号","relation":"before","evidence":["m1"],"reason":"原文如何支持此先后或接续"}],"pending":[{"id":"p1","refs":["m1"],"question":"具体尚未确定的事项"}],"resolved":[{"id":"已有U编号","refs":["m1"],"reason":"原问题的答案及支持它的本章依据"}],"callbacks":[{"from":"旧材料ID","to":"m1","relation":"clarifies","reason":"针对旧材料中哪一事项补充了什么"}]}}
kinds可多选内心/行为/话语/现场/书面内容；scene无法定位可为null；edges.relation选before/continues；callbacks.relation选recalls/clarifies。示例字段是格式，不要求产生示例中的关系或未决；无操作用空数组。输出前核对每条材料主述时刻、每条边连接的事项、每个resolved回答的问题是否与其编号对应。
'''

def empty():
    return dict(revision=0,next_node=1,next_pending=1,materials={},nodes={},edges=[],pending={},resolutions=[],callbacks=[],chapters=[])

def packet(state, units, chapter, archive=None, gap=False):
    # Send all unresolved components and their original evidence; no invented summary.
    outgoing={e['from'] for e in state['edges']}
    frontier=[n for n in state['nodes'] if n not in outgoing]
    refs={m for n in frontier for m in state['nodes'][n]['materials']}
    refs.update(r for p in state['pending'].values() for r in p['refs'])
    return dict(chapter=chapter,units=units,progress=dict(revision=state['revision'],frontier=[state['nodes'][n] for n in frontier],edges=state['edges'],nodes=list(state['nodes'].values())),pending=list(state['pending'].values()),materials=[state['materials'][r] for r in sorted(refs)],archive=archive or [],gap_before=gap)

def apply(state, data, payload):
    s=deepcopy(state); chapter=payload['chapter']
    if chapter in s['chapters']: raise ValueError('chapter already committed')
    clean=parse_scene({'schema':VERSION,**data['material']},payload['units'])
    prefix=f'c{chapter:03d}:'; mids={m['id']:prefix+m['id'] for m in clean['materials']}
    current=set(mids.values()); available={m['id'] for m in payload['materials']+payload['archive']}|current
    def ref(x):
        y=mids.get(x,x)
        if y not in available:raise ValueError('undelivered source reference '+str(x))
        return y
    def refs(xs):
        if not xs:raise ValueError('empty evidence')
        return [ref(x) for x in xs]
    for m in clean['materials']:
        m['id']=mids[m['id']];m['scene']=prefix+m['scene'] if m['scene'] else None;s['materials'][m['id']]=m
    t=data['timeline']; mapping={};assigned=[]
    for n in t['nodes']:
        if n['id'] in mapping or n['id'] in s['nodes']:raise ValueError('node identity collision')
        key=f"T{s['next_node']:06d}";s['next_node']+=1;mapping[n['id']]=key
        rs=refs(n['materials'])
        if any(r not in current for r in rs):raise ValueError('new node contains old material')
        assigned+=rs;s['nodes'][key]=dict(id=key,materials=rs,description=n['description'],chapter=chapter)
    if set(assigned)!=current or len(assigned)!=len(current):raise ValueError('material temporal membership')
    for e in t['edges']:
        a=mapping.get(e['from'],e['from']);b=mapping.get(e['to'],e['to'])
        if a not in s['nodes'] or b not in s['nodes'] or a==b or e['relation'] not in ('before','continues'):raise ValueError('temporal edge')
        s['edges'].append(dict(e,**{'from':a,'to':b,'evidence':refs(e['evidence'])}))
    graph={k:[] for k in s['nodes']}
    for e in s['edges']:graph[e['from']].append(e['to'])
    active=set();done=set()
    def visit(n):
        if n in active:raise ValueError('temporal cycle')
        if n in done:return
        active.add(n)
        for v in graph[n]:visit(v)
        active.remove(n);done.add(n)
    for n in graph:visit(n)
    for r in t['resolved']:
        if r['id'] not in s['pending']:raise ValueError('unknown pending resolution')
        rs=refs(r['refs'])
        if not current.intersection(rs):raise ValueError('resolution needs new evidence')
        s['resolutions'].append(dict(r,refs=rs,original=s['pending'].pop(r['id']),chapter=chapter))
    for p in t['pending']:
        key=f"U{s['next_pending']:06d}";s['next_pending']+=1
        s['pending'][key]=dict(id=key,refs=refs(p['refs']),question=p['question'],chapter=chapter)
    for c in t['callbacks']:
        if c['relation'] not in ('recalls','clarifies'):raise ValueError('callback relation')
        a=ref(c['from']);b=ref(c['to'])
        if b not in current:raise ValueError('callback target not current')
        s['callbacks'].append(dict(c,**{'from':a,'to':b}))
    s['chapters'].append(chapter);s['revision']+=1
    s['source_fingerprint']=digest(payload);s['semantic_status']='model_proposed_requires_review'
    return s


def decode_response(text):
    """Only recover an omitted material-wrapper brace; never repair content."""
    import json
    try:return json.loads(text)
    except json.JSONDecodeError:
        marker=',"timeline":'
        if text.count(marker)!=1:raise
        at=text.index(marker)
        repaired=text[:at]+'}'+text[at:]
        d=json.loads(repaired)
        if not {'material','timeline'} <= set(d) or not all(isinstance(d[k],dict) for k in ('material','timeline')):raise ValueError('unrecoverable wrapper')
        return d

def review_overlay(state, *, reopen=(), remove_edges=()):
    """Explicit source review, recorded separately; never rewrite model receipts."""
    s=deepcopy(state);actions=[]
    for key in reopen:
        matches=[r for r in s['resolutions'] if r['id']==key]
        if len(matches)!=1:raise ValueError('review resolution identity')
        original=matches[0]['original']
        s['pending'][key]=deepcopy(original)
        actions.append(dict(operation='reopen',id=key))
    for a,b in remove_edges:
        matches=[e for e in s['edges'] if e['from']==a and e['to']==b]
        if not matches:raise ValueError('review edge missing')
        s['edges']=[e for e in s['edges'] if not(e['from']==a and e['to']==b)]
        actions.append(dict(operation='remove_edge',source=a,target=b))
    s['review_actions']=actions;s['semantic_status']='partially_reviewed_not_accepted'
    return s
