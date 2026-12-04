"""Experimental temporal framing followed by source-grounded action extraction."""
from copy import deepcopy
from .episode_materials import accept as accept_episode

TIME_SYSTEM = '''你是整理叙事材料的案件分析员，在故事外整理发生时间和连续经历，不扮演人物。
职责：阅读完整连续原文与reference中已有时间进度，把有意义的经历按时间归属整理。当前交互可保持大段，不按每个动词切段。把过去发生的事与当前回想该事区分；假设、计划、人物判断不当作已经发生的旧事。不能确定具体先后就保留散块，不补日期。多条线可并存，不强排成唯一顺序；叙述顺序不自动等于发生顺序。
只整理时间，不判断谁获得什么，也不细拆人物言行思想。account可去掉重复修辞，但保留重要提议、条件、回应和变化，不能用简短结论替代整段经历。原文由本地完整保留并送给下一步。
输出JSON {"segments":[{"units":["输入中已有的原文单元ID"],"placement":"current/past/future/hypothetical/unknown","account":"这段经历的保义概述","cue":"原文时间依据，没有明确词则为空字符串","relative_to":null,"relation":"before/after/overlap/unknown"}]}。
segments可有任意多个实例。relative_to是本次segments列表中另一项的从0开始位置，或reference.anchors已有ID；不明确留null，relation=unknown。它只说明该项相对所指项的时间，不表示因果。每个原文单元至少覆盖一次；同一段兼有回忆及当前行为可归入多个时间片，account明确各自内容，不复制成两次发生。units是出处定位而非要求整段内容都属于该时间。
示例：原文“她想起去年搬家，随后起身关窗”。可以保留当前回想与关窗一项，过去搬家一项，后者before前者；未写搬家具体日期就不补。若只是“如果搬家会怎样”，属于设想，不生成已经搬家的旧事实。示例仅说明格式，不要求材料中一定有旧事。
reference为空代表没有已确认的前段锚点，不能自行虚构；人物、地点、背景可随相关经历保留，不要求它们一定成为独立时间事件。不输出推理、编号或角色记忆。'''

DETAIL_SYSTEM = '''你是整理叙事材料的案件分析员，在故事外还原人物经历，不扮演人物。
输入包含原文、已确认实体、上一阶段提出的时间段与时间关系。时间段是待核的组织依据，原文是核对依据；不要仅从account再次转述。参考时间可为空，不能虚构。按segments逐项整理，保持时间归属，过去发生的事不当当前重新发生。若时间分段有错，返回conflicts说明并停止该段，不强行编排。
每段保留一次完整经历的提议、回应、条件、决定和变化。经历内部parts是可扩展的行为内容实例列表，一个角色可有多项，多角色可以交替出现，不限制人数。按已明确的发生进展排列；同时发生可相邻保留，不宣称相邻就有因果。不要按每个动词或修饰另建经历。
每个part只给一个清楚的行为内容性质。具体思想与实际动作可以在同一句、同一经历中同时存在，不要用整句的主性质覆盖另一种内容。例如“她担心错过车，合上书说我们走吧”：具体担心归inner，合书与说话可合为expressed；不是只因出现担心就把合书放进inner。无具体内容的附带思索、神态语气可随言行保留，不逐词拆。修饰跟对应行为走。多人共同动作可保留在正文中，主体不明确留null，不造人物。
输出JSON {"segments":[{"segment":"输入的段ID","parts":[{"actor":"已有实体ID或null","kind":"expressed/inner/context/uncertain","content":"保义内容","text":["相应原文连续片段"]}]}],"conflicts":[]}。
expressed是实际言语和外显动作，不等于全员获得；inner是具体内心内容；context是人物过往、背景等叙述；不确定用uncertain。原文人物说法、设想保持其性质，不升级成事实。说给谁不等于附和谁，原文不足以明确对象就不指定。引用原话保真，转述使用{{实体ID}}指人物，系统真名不自动成为角色知情。
每个指定时间段一次，可有多个parts。text来自原文，可以多个连续片段，不拼造句子。原文引用编号、位置由本地处理；不生成知情关系、心理数值、解释或个人记忆。重要细节保留，不以概括替代关键条件。不明确的时间归属沿用unknown，不为输出整齐补事实。'''


def time_packet(source, reference=None):
    return dict(entities=deepcopy(source['entities']), units=deepcopy(source['units']),
                reference=deepcopy(reference or {'anchors': [], 'unresolved': []}))


def accept_time(p, data):
    if set(data) != {'segments'} or not isinstance(data['segments'], list) or not data['segments']:
        raise ValueError('temporal segments')
    valid = {u['id'] for u in p['units']}; covered = set(); result = []
    anchors = {a['id'] for a in p['reference']['anchors']}
    for i, s in enumerate(data['segments']):
        if set(s) != {'units','placement','account','cue','relative_to','relation'}:
            raise ValueError('temporal fields')
        if not isinstance(s['units'], list) or not s['units'] or not set(s['units']) <= valid:
            raise ValueError('temporal source')
        if s['placement'] not in {'current','past','future','hypothetical','unknown'} or s['relation'] not in {'before','after','overlap','unknown'}:
            raise ValueError('temporal vocabulary')
        if not isinstance(s['account'],str) or not s['account'].strip() or not isinstance(s['cue'],str):
            raise ValueError('temporal text')
        cue=s['cue']
        cue_status = 'empty' if not cue else ('verbatim' if any(cue in u['text'] for u in p['units']) else 'unlocated_description')
        target=s['relative_to']
        if target is None:
            if s['relation']!='unknown':raise ValueError('temporal missing anchor')
        elif type(target) is int:
            if not 0<=target<len(data['segments']) or target==i:raise ValueError('temporal local target')
            target=f't{target+1:04d}'
        elif not isinstance(target,str) or target not in anchors:raise ValueError('temporal prior target')
        covered.update(s['units']); result.append(dict(s,id=f't{i+1:04d}',relative_to=target,cue_status=cue_status))
    if covered != valid:raise ValueError('temporal omitted source units')
    edges={s['id']:[] for s in result}
    for s in result:
        t=s['relative_to']
        if t in edges and s['relation'] in {'before','after'}:
            a,b=(s['id'],t) if s['relation']=='before' else (t,s['id'])
            edges[a].append(b)
    def visit(n,path):
        if n in path:raise ValueError('temporal cycle')
        for nxt in edges[n]:visit(nxt,path|{n})
    for n in edges:visit(n,set())
    return dict(schema='temporal-episodes-v1',segments=result,reference=deepcopy(p['reference']))


def detail_packet(source, time):
    return dict(entities=deepcopy(source['entities']),units=deepcopy(source['units']),
                segments=deepcopy(time['segments']),reference=deepcopy(time['reference']))


def accept_detail(p,data):
    if set(data)!={'segments','conflicts'} or not isinstance(data['conflicts'],list):raise ValueError('detail shape')
    if data['conflicts']:raise ValueError('model reported temporal conflict')
    rows=data['segments']; ids=[s['id'] for s in p['segments']]
    if len(rows)!=len(ids) or {r['segment'] for r in rows}!=set(ids):raise ValueError('detail coverage')
    ordered={r['segment']:r for r in rows}; result=[]
    for i,seg in enumerate(p['segments']):
        row=ordered[seg['id']]
        if set(row)!={'segment','parts'}:raise ValueError('detail fields')
        local=dict(entities=p['entities'],units=[u for u in p['units'] if u['id'] in seg['units']])
        accepted=accept_episode(local,dict(experiences=[dict(parts=row['parts'])]))
        if accepted['pending']:raise ValueError('detail source unresolved')
        e=accepted['experiences'][0]; e['id']=f'e{i+1:04d}'
        for j,part in enumerate(e['parts']):part['id']=f"{e['id']}:p{j+1:03d}"
        e['temporal']=deepcopy(seg);result.append(e)
    return dict(schema='temporal-episode-details-v1',experiences=result,pending=[],personal_memory=False)
