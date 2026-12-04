"""Scene-scale experiences with attached temporal facets, not one episode per time slice."""
from copy import deepcopy
from .lean_materials import accept as locate
from .episode_materials import accept as accept_episode
from .temporal_episodes import time_packet

SCENE_SYSTEM = '''你是故事外的案件分析员，整理叙事材料的场景经历与时间上下文，不扮演人物。
任务：按一个场景左右的连续交互、遭遇组织scenes。场景不是仅按地点机械划分；围绕仍在继续的交互保留整体。换说话者、从发言转入心理、插入背景，不自动切新场景。明显换场、跳到另一段独立经历时才分开。不规定场景数量。
读取reference已有时间进度；为空就没有可靠前序锚点，不造日期。时间是经历的定位与内部约束，不是切碎经历的刀。当前回想与过去发生的事分别表达，但过去散块附在相关场景中，不挤走当前进展。计划和假设不是已经发生的旧事。
输出JSON {"scenes":[{"units":["已有原文单元ID"],"account":"整段交互的保义梗概","time_notes":[{"text":["支持时间说明的连续原文片段"],"account":"哪件内容处在什么时间，保留不明确之处","placement":"current/past/future/hypothetical/unknown","relation_to_scene":"before/during/after/unknown"}]}]}。
每个原文单元至少归入一个场景，原文由本地完整保留。time_notes可为空或多个实例，仅保留有意义的时间说明：例如先前经历、已经开始且持续的活动、后续计划；不按每个动作另造时间点，不要求精确秒数。text逐字取原文，分开的引文分开放，位置编号本地做；account是说明而非证据原话。
示例：两人交谈时，一人想起去年搬家并合上书回答，另一人接话。这可以是一段场景经历；去年搬家是before的附属散块，当前回想和回答仍在本场景内。若文本说另一人从刚才起一直等候，可说明等候与交谈重叠，不把等候切成另一段经历。
account适度去文学重复，保留主要提议、回应、条件和变化，不代替原文。此步不拆行为、不判知情、不反推心理、不建立因果，系统人物名字不等于角色知道真名。'''

DETAIL_SYSTEM = '''你是故事外的案件分析员，基于原文细分已组织的完整经历，不扮演人物。
输入scenes是完整经历的组织建议，time_notes是内部时间说明，不是另一批独立经历。units是完整原文，不只靠account转述。保留每个scene的整体交互，将内部行为实例放在parts列表，不因多个time_notes再切经历。原组织确有矛盾时用conflicts说明，不自行补剧情。
输出JSON {"scenes":[{"scene":"已有场景ID","parts":[{"actor":"已有实体ID或null","kind":"expressed/inner/context/uncertain","content":"保义内容","text":["相应原文连续片段"],"time_notes":["适用的已有时间说明ID，没有则空"]}]}],"conflicts":[]}。
parts数量可变，同一人物可多次出现，多人可交替回应。沿清楚的经历进展组织；同时或更早开始的内容依time_notes保留，数组先后不自动证明发生先后或因果。时间说明只在适用部分引用，不整场强套。当前想起过去某事不等于该事当前又发生。
expressed是实际言语与外显动作，inner是具体未说思想，context是背景，uncertain是不能确定。例：“她担心错过车，合上书说走吧”：担心是inner，合书与说话可合为expressed，同属一段经历。整句的主性质不能吞掉另一种行为。无具体内容的附带思索、动作、语气可随言行保留，不逐词拆分；连续同类内容可合并，但不能跨过另一段实际动作改变顺序。多人共同参与的行为可保留在正文，不重复复制。
保留提议、回应、条件、决定和变化。具体思想、成长背景不混入公开发言；实际做了不写成只是想做。人物说法和设想不升级为事实。不判谁听见看见。说给谁不等于附和谁，不确定对象不要补。
actor使用输入实体ID，转述人物用{{实体ID}}，引语原话不换称呼。text必须从原文选，可多段，不能拼造引用；本地负责引用定位和编号。没有原文明写的具体思想不补，不生成知情或私人记忆。'''

def accept_scenes(p,data):
    if isinstance(data,dict) and set(data)=={'type','scenes'} and data['type']=='json_object':
        data=dict(scenes=data['scenes'])
    if set(data)!={'scenes'} or not isinstance(data['scenes'],list) or not data['scenes']:raise ValueError('scene shape')
    valid={u['id'] for u in p['units']}; covered=set(); scenes=[]
    for i,s in enumerate(data['scenes'],1):
        if set(s)!={'units','account','time_notes'} or not isinstance(s['units'],list) or not s['units'] or not set(s['units'])<=valid:raise ValueError('scene source')
        if not isinstance(s['account'],str) or not s['account'].strip() or not isinstance(s['time_notes'],list):raise ValueError('scene content')
        sid=f's{i:04d}'; notes=[]
        local=dict(entities=p['entities'],units=[u for u in p['units'] if u['id'] in s['units']])
        for j,n in enumerate(s['time_notes'],1):
            if set(n)!={'text','account','placement','relation_to_scene'}:raise ValueError('time note shape')
            if n['placement'] not in {'current','past','future','hypothetical','unknown'} or n['relation_to_scene'] not in {'before','during','after','unknown'}:raise ValueError('time note vocabulary')
            if not isinstance(n['account'],str) or not n['account'].strip():raise ValueError('time note account')
            resolved=locate(local,dict(items=[dict(actor=None,kind='description',text=n['text'])]))
            if resolved['pending']:raise ValueError('time note source unresolved')
            notes.append(dict(n,id=f'{sid}:t{j:03d}',source_refs=resolved['items'][0]['source_refs']))
        scenes.append(dict(s,id=sid,time_notes=notes));covered.update(s['units'])
    if covered!=valid:raise ValueError('scene coverage')
    return dict(schema='scene-episodes-v1',scenes=scenes,reference=deepcopy(p['reference']))

def detail_packet(source,scene):
    return dict(entities=deepcopy(source['entities']),units=deepcopy(source['units']),scenes=deepcopy(scene['scenes']),reference=deepcopy(scene['reference']))

def accept_detail(p,data):
    # Some replies put the same conflict list on each scene. Preserve conflicts;
    # only normalize this wrapper, never change semantic parts or time choices.
    if set(data)=={'scenes'} and isinstance(data['scenes'],list) and data['scenes'] and all(isinstance(r,dict) and set(r)=={'scene','parts','conflicts'} and isinstance(r['conflicts'],list) for r in data['scenes']):
        data=dict(scenes=[{k:v for k,v in r.items() if k!='conflicts'} for r in data['scenes']],conflicts=[c for r in data['scenes'] for c in r['conflicts']])
    if set(data)!={'scenes','conflicts'} or not isinstance(data['conflicts'],list) or data['conflicts']:raise ValueError('scene detail conflict/shape')
    rows=data['scenes']; ids={s['id'] for s in p['scenes']}
    if len(rows)!=len(ids) or {r['scene'] for r in rows}!=ids:raise ValueError('scene detail coverage')
    byid={r['scene']:r for r in rows}; episodes=[]
    for i,s in enumerate(p['scenes'],1):
        row=byid[s['id']]
        if set(row)!={'scene','parts'}:raise ValueError('scene detail fields')
        notes={n['id'] for n in s['time_notes']}; stripped=[]
        for part in row['parts']:
            if set(part)!={'actor','kind','content','text','time_notes'} or not isinstance(part['time_notes'],list) or not set(part['time_notes'])<=notes:raise ValueError('part temporal references')
            stripped.append({k:v for k,v in part.items() if k!='time_notes'})
        local=dict(entities=p['entities'],units=[u for u in p['units'] if u['id'] in s['units']])
        r=accept_episode(local,dict(experiences=[dict(parts=stripped)]))
        if r['pending']:raise ValueError('scene detail source unresolved')
        e=r['experiences'][0];e['id']=f'e{i:04d}';e['scene']=s['id'];e['time_notes']=deepcopy(s['time_notes'])
        for j,(part,original) in enumerate(zip(e['parts'],row['parts']),1):
            part['id']=f"{e['id']}:p{j:03d}";part['time_notes']=list(original['time_notes'])
        episodes.append(e)
    return dict(schema='scene-episode-details-v1',experiences=episodes,pending=[],personal_memory=False)
