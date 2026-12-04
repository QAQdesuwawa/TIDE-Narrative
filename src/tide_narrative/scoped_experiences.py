"""Independent semantic facets over source ranges within intact experiences."""
from copy import deepcopy
from .lean_materials import accept as locate

SYSTEM = '''你是故事外的案件分析员，把连续原文整理成可按范围引用的完整经历，不扮演角色。
输入scenes是场景组织建议，原文是依据。每个scene仍是一段经历；内部scopes只是可引用内容范围，不是各自独立记忆。保留完整往来和先后，不逐个修饰拆项。读取上下文理解省略主语，不把说给谁当成附和谁。
旧的“公开/内心/背景”单选分类已取消。分别说明范围的表达方式与内容所指时间，两轴各可多选：forms=speech/action/thought/narration/uncertain；about_time=current/past/future/hypothetical/unknown。speech说明某人说了，不证明所说内容为真；narration指叙述者背景信息，不自动代表角色知道。过去是内容时间，不妨碍当前说话；thought是具体思想，不应把同句实际动作一起吞掉。
例：她说“我小时候住海边”，一个范围可同时forms=[speech]、about_time=[past]，说明当前说话讲的是过去，不能以past排除听众获取。作者写“从小住海边的她起身回答”则背景范围forms=[narration]、about_time=[past]，起身回答范围forms=[action,speech]、about_time=[current]，同属一段经历。担心误车并合书说走吧，具体担心与外显言行分范围；没有具体内容的附带思索和语气可随言行保留，不逐词拆。
输出JSON {"scenes":[{"scene":"已有ID","scopes":[{"actor":"已有实体ID或null","forms":["表达方式"],"about_time":["内容时间"],"content":"保义内容","text":["支持内容的连续原文"],"links":[{"target":0,"relation":"accompanies/background_for/content_of"}]}]}]}。
scopes不限数量，links只用于同一scene内确有依据的内容关系，target是从0开始的scope位置，不能自指，无需链接则空。accompanies表示共同发生，background_for是背景说明，content_of是内容归属，不把相邻默认当因果；无把握留空。复杂句可以有多个范围，范围可重叠，避免重复改写同一意思。不同属性必须针对本范围内容，不给整段随便叠标签。
关键提议、回应、条件、变化与具体思想保留，文学重复可简化。引用保真，正文转述用{{实体ID}}表示参与者。text逐字取原文，不拼造；编号和引用位置本地生成。不判断谁获得什么，不把作者知道或系统真名变成所有角色知道。现有time_notes仅供参考，遇到当前预期和未来内容要分清，不将计划当发生。'''

ACQUIRE_SYSTEM = '''你是故事外的材料获取核对员，不扮演任何角色。输入是完整场景经历及可引用内容范围，原文供核对。你为每个observer判断每个scope实际获取方式。
自身做/说/具体想的内容可own；他人的话语heard、外显动作seen、二者both；作者背景不自动成为任何人的已知。内容谈过去不妨碍现在听到，听到陈述不等于独立证实该事。forms与about_time是不同维度，不能将past当私密，也不能因为有speech就整包放行。具体私人思想、未公开真名不能随旁观交付。无依据用unestablished，不等于不知道。
输出JSON {"任务ID":{"范围ID":{"mode":"own/heard/seen/both/unestablished","selection":"full/excerpts/none","excerpts":[{"text":"实际获得的连续原文范围","content":"仅表达获得的内容"}]}}}。每个指定范围一次。
确实可完整取得用full，excerpts空；只获得其中一部分用excerpts，精确选择原文，别带内心解释和作者背景；无法证明获取用none且mode=unestablished。own仅适用observer是范围主体且内容是其自身经历，不能据主体字段把作者对他的全部背景都当作已知。无需重写整段经历，原文证据不直接交付，个人经历由本地按原排列组装。'''

def accept(p,data):
    if isinstance(data,dict) and set(data)=={'type','scenes'} and data['type']=='json_object':
        data=dict(scenes=data['scenes'])
    if set(data)!={'scenes'} or not isinstance(data['scenes'],list):raise ValueError('scopes shape')
    expected={s['id'] for s in p['scenes']}
    if len(data['scenes'])!=len(expected) or {s['scene'] for s in data['scenes']}!=expected:raise ValueError('scopes coverage')
    rows={s['scene']:s for s in data['scenes']}; scenes=[]
    for original in p['scenes']:
        row=rows[original['id']];scopes=[]
        if set(row)!={'scene','scopes'} or not isinstance(row['scopes'],list) or not row['scopes']:raise ValueError('scopes rows')
        local=dict(entities=p['entities'],units=[u for u in p['units'] if u['id'] in original['units']])
        for i,s in enumerate(row['scopes']):
            links_status='provided' if 'links' in s else 'not_provided'
            if set(s)=={'actor','forms','about_time','content','text'}:
                s=dict(s,links=[])
            if set(s)!={'actor','forms','about_time','content','text','links'}:raise ValueError('scope fields')
            for key,allowed in [('forms',{'speech','action','thought','narration','uncertain'}),('about_time',{'current','past','future','hypothetical','unknown'})]:
                if not isinstance(s[key],list) or not s[key] or not set(s[key])<=allowed:raise ValueError('scope facets')
            if not isinstance(s['content'],str) or not s['content'].strip() or not isinstance(s['links'],list):raise ValueError('scope content')
            links=[]
            for link in s['links']:
                if set(link)!={'target','relation'} or type(link['target']) is not int or not 0<=link['target']<len(row['scopes']) or link['target']==i or link['relation'] not in {'accompanies','background_for','content_of'}:raise ValueError('scope link')
                links.append(dict(link,target=f"{original['id']}:r{link['target']+1:03d}"))
            located=locate(local,dict(items=[dict(actor=s['actor'],kind='uncertain',text=s['text'])]))
            if located['pending']:raise ValueError('scope quote unresolved')
            scopes.append(dict(s,id=f"{original['id']}:r{i+1:03d}",links=links,links_status=links_status,source_refs=located['items'][0]['source_refs']))
        scenes.append(dict(id=original['id'],scopes=scopes))
    return dict(schema='scoped-experiences-v1',scenes=scenes,personal_memory=False)

def acquisition_packet(source,materials):
    ids=[s['id'] for e in materials['scenes'] for s in e['scopes']]
    return dict(entities=deepcopy(source['entities']),units=deepcopy(source['units']),scenes=deepcopy(materials['scenes']),tasks={f'o{i}':dict(observer=e['id'],scopes=ids) for i,e in enumerate(source['entities'])})

def accept_acquisition(p,data):
    if set(data)!=set(p['tasks']):raise ValueError('acquisition tasks')
    index={s['id']:s for e in p['scenes'] for s in e['scopes']};views={};audit=[]
    for key,task in p['tasks'].items():
        rows=data[key];selected={}
        if set(rows)!=set(task['scopes']):raise ValueError('acquisition coverage')
        for sid,row in rows.items():
            if set(row)!={'mode','selection','excerpts'} or row['mode'] not in {'own','heard','seen','both','unestablished'} or not isinstance(row['excerpts'],list):raise ValueError('acquisition shape')
            s=index[sid]
            if row['selection']=='none':
                if row['mode']!='unestablished' or row['excerpts']:raise ValueError('acquisition none')
                audit.append(dict(observer=task['observer'],scope=sid,decision=deepcopy(row)));continue
            if row['mode']=='unestablished' or (row['mode']=='own' and s['actor']!=task['observer']):raise ValueError('acquisition actor')
            if row['selection']=='full':
                if row['excerpts']:raise ValueError('full excerpts')
                content=s['content']
            elif row['selection']=='excerpts':
                if not row['excerpts']:raise ValueError('empty excerpts')
                pieces=[]
                for ex in row['excerpts']:
                    if set(ex)!={'text','content'} or not all(isinstance(v,str) and v.strip() for v in ex.values()):raise ValueError('excerpt fields')
                    matches=[]
                    for ref in s['source_refs']:
                        start=0
                        while (at:=ref['quote'].find(ex['text'],start))>=0:
                            matches.append((ref['start']+at,ref['source']))
                            start=at+1
                    if len(set(matches))!=1:raise ValueError('excerpt source unresolved')
                    pieces.append((matches[0][0],ex['content']))
                content='\n'.join(c for _,c in sorted(pieces))
            else:raise ValueError('acquisition selection')
            selected[sid]=dict(scope=sid,actor=s['actor'],mode=row['mode'],content=content)
            audit.append(dict(observer=task['observer'],scope=sid,decision=deepcopy(row)))
        views[task['observer']]=[dict(scene=e['id'],contents=[selected[s['id']] for s in e['scopes'] if s['id'] in selected]) for e in p['scenes']]
    return dict(schema='scoped-views-v1',views=views,audit=audit,status='candidate')
