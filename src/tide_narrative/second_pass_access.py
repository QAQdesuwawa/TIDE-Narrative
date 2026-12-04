"""Explicit second-pass acquisition selections; modes never select text."""
from copy import deepcopy
from .second_pass_compact import prepare,accept as accept_flat

SYSTEM='''你是故事外的案件分析员。当前完成第二轮：沿第一轮的场景和时间材料，整理人物经历及各角色取得的内容。
输入entities是系统人物索引，scenes中的passages为连续正文，context和time_notes辅助理解。短id用于引用来源；人物实际知道的称呼以故事里的交谈、自我介绍和揭露为依据。
输出按场景排列完整交互episode。每个episode有两张配套表：contents记有意义的内容，access明确角色取得其中哪几项以及取得方式。
contents按交互推进排列，每项表达一份能整体取得的语义内容。具体思想和公开言行分别列项，附带的动作、神态和语气随对应言行保留。一句原文可以形成多项，共用同一来源；一项也可以引用多个来源。完整交互保存在episode层。甲问、乙答、甲回应依次保留。
access的contents填写本episode内容列表的位置，从0开始计数。该角色取得这些位置对应的全部content；modes仅描述获取途径：self自身经历、heard听到、seen看到、understood由公开信息理解。同一角色可有多条access，多个位置可一起引用。模型决定语义范围，本地按照位置恢复正文和来源。
具体思想与推论依据上下文归属actor；角色推论写为“某角色推测……”。第三人称叙述也可承载角色认知。作者背景、解释和评价保留在contents中，按实际关联记录access；归属含混可actor=null、forms=["uncertain"]，等待后续衔接。私人思想的access属于思想主体，公开言行的access结合当时交互与在场情况。主体自身的实际言行思想也以self取得。
例：甲心想“我需要准备时间”，合上本子说“明天谈”；乙问“几点”，甲答“九点”。同一个episode的contents依次为0甲的具体思想、1甲合本子并说话、2乙提问、3甲回答。access可写：甲取得[0,1,3]方式self；甲取得[2]方式heard；乙取得[1]方式heard和seen；乙取得[2]方式self；乙取得[3]方式heard。内容0和1可共用原文来源。这样“取得什么”和“如何取得”各有明确位置。
输出JSON {"scenes":[{"scene":"输入场景id","episodes":[{"contents":[{"actor":"实体id或null","forms":["speech/action/thought/narration/uncertain中的适用项"],"about_time":["current/past/future/hypothetical/unknown中的适用项"],"content":"保义表达，叙述人物用{{实体id}}，引语保留原称呼","sources":["passage id"]}],"access":[{"observer":"实体id","contents":[0],"modes":["self/heard/seen/understood中的适用项"]}]}]}]}。
围绕重要提议、回应、具体思想、决定和变化保留详略；人物过往经历与有意义的环境事实也可作为材料。回忆内容标past，当前回想位置沿交互推进。sources为证据上下文，角色交付由access指向的content组成。编号分配、原文定位、落盘和版本由本地完成。'''

def accept(archive,data):
    if data.get('type')=='json_object':data={k:v for k,v in data.items() if k!='type'}
    if set(data)!={'scenes'}:raise ValueError('selection envelope')
    entities={e['id'] for e in archive['entities']};flat=[];groups={}
    for scene in data['scenes']:
        if set(scene)!={'scene','episodes'} or not scene['episodes']:raise ValueError('episode fields')
        scopes=[];saved=[]
        for ep in scene['episodes']:
            if set(ep)!={'contents','access'} or not ep['contents']:raise ValueError('explicit access required')
            start=len(scopes);items=deepcopy(ep['contents'])
            for item in items:
                if set(item)!={'actor','forms','about_time','content','sources'}:raise ValueError('content fields')
                item['acquisitions']=[]
            for edge in ep['access']:
                if set(edge)!={'observer','contents','modes'} or edge['observer'] not in entities:raise ValueError('access fields')
                ix=edge['contents']
                if not isinstance(ix,list) or not ix or any(type(i) is not int or not 0<=i<len(items) for i in ix) or len(ix)!=len(set(ix)):raise ValueError('content selection')
                if not isinstance(edge['modes'],list) or not edge['modes'] or set(edge['modes'])-{'self','heard','seen','understood'}:raise ValueError('access modes')
                for i in ix:
                    rows=items[i]['acquisitions'];old=next((a for a in rows if a['observer']==edge['observer']),None)
                    if old:old['modes']=list(dict.fromkeys(old['modes']+edge['modes']))
                    else:rows.append(dict(observer=edge['observer'],modes=deepcopy(edge['modes'])))
            scopes.extend(items);saved.append(dict(start=start,count=len(items),access=deepcopy(ep['access'])))
        flat.append(dict(scene=scene['scene'],scopes=scopes));groups[scene['scene']]=saved
    result=accept_flat(archive,dict(scenes=flat));result['schema']='second-pass-explicit-access-v5'
    for scene in result['scenes']:
        scene['episodes']=[]
        for i,g in enumerate(groups[scene['id']]):
            eid=f"{scene['id']}:e{i+1:03d}";items=scene['scopes'][g['start']:g['start']+g['count']]
            for item in items:item['episode']=eid
            scene['episodes'].append(dict(id=eid,contents=[s['id'] for s in items],access=[dict(observer=e['observer'],contents=[items[j]['id'] for j in e['contents']],modes=e['modes']) for e in g['access']]))
    return result

def project_episode(scene,episode,observer):
    """Read exact explicit selections, preserving source order; no mode/text inference."""
    chosen={key for edge in episode['access'] if edge['observer']==observer for key in edge['contents']}
    return [deepcopy(s) for s in scene['scopes'] if s['id'] in chosen]

def hold_legacy(result):
    return dict(status='requires_explicit_content_selection',original=deepcopy(result),character_views_published=False)
