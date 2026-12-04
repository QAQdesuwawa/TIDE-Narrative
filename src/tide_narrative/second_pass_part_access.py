"""Material-local content selection; routes describe acquisition, not its extent."""
from copy import deepcopy
from .second_pass_information import accept as accept_information
from .second_pass_compact import prepare

EXAMPLE_SOURCE = '林岚以前修过这座桥。此刻她和陈越站在桥头，周宁在墙后，只能听见他们的谈话。林岚想到备用绳索已断、自己还没来得及告诉同伴，担心贸然通过会出事；她收起地图，平静地说：“今天先在这里扎营，明早再走。”陈越看见她收起地图，听见安排，心里猜测她可能还有顾虑，随即点头说：“好，我去拿帐篷。”周宁在墙后听见了两人的话。'
EXAMPLE_MATERIAL = {'parts': [{'subjects': [{'entity': 'a', 'roles': ['described']}], 'forms': ['narration'], 'about_time': ['past'], 'content': '{{a}}以前修过这座桥。'}, {'subjects': [{'entity': 'a', 'roles': ['thinker']}], 'forms': ['thought'], 'about_time': ['current'], 'content': '{{a}}想到备用绳索已断、自己尚未告知同伴，担心贸然通过会出事。'}, {'subjects': [{'entity': 'a', 'roles': ['performer']}], 'forms': ['action'], 'about_time': ['current'], 'content': '{{a}}收起地图。'}, {'subjects': [{'entity': 'a', 'roles': ['performer']}], 'forms': ['speech'], 'about_time': ['current'], 'content': '{{a}}平静地说：“今天先在这里扎营，明早再走。”'}, {'subjects': [{'entity': 'b', 'roles': ['thinker']}], 'forms': ['thought'], 'about_time': ['current'], 'content': '{{b}}根据{{a}}收起地图和扎营安排，猜测她可能还有顾虑。'}, {'subjects': [{'entity': 'b', 'roles': ['performer']}], 'forms': ['action'], 'about_time': ['current'], 'content': '{{b}}点头。'}, {'subjects': [{'entity': 'b', 'roles': ['performer']}], 'forms': ['speech'], 'about_time': ['current'], 'content': '{{b}}说：“好，我去拿帐篷。”'}], 'got_by': [{'observer': 'a', 'parts': [1], 'modes': ['internal']}, {'observer': 'b', 'parts': [2], 'modes': ['visual']}, {'observer': 'b', 'parts': [3], 'modes': ['auditory']}, {'observer': 'b', 'parts': [4], 'modes': ['internal', 'inferred']}, {'observer': 'a', 'parts': [5], 'modes': ['visual']}, {'observer': 'a', 'parts': [6], 'modes': ['auditory']}, {'observer': 'c', 'parts': [3, 6], 'modes': ['auditory']}]}

SYSTEM = """你是故事外的案件分析员，完成第二轮材料整理。输入entities用于系统人物定位，scenes的context/time_notes给场景时间，passages是连续原文及来源id。
沿交互推进组织episodes和segments；segment关联原文，materials保存连续的一段内容。一份material内用parts表达有意义的不同部分，got_by记录各角色取得其中哪些部分以及取得途径。比如一段包含私人权衡和公开宣布，仍保存在一个material，两个part分别表达，获取关系分别选取。附带动作、神态、语气可随对应言行保存。细分服务于意义和获取范围，详略随重要提议、回应、具体思想、决定与变化安排。
每个part有subjects、forms、about_time、content。subjects记录performer实施言行、thinker持有思想推论、described背景涉及人物，可多人或为空。第三人称也可承载人物思想推论，结合上下文判断；推论保留某角色推测的性质。作者背景与解释也可成为part，角色实际取得另在got_by里表达。
got_by中的parts是当前material的parts列表位置，从0开始。每个关系所选择的部分才是该角色实际取得的内容。同一角色可有多条关系，多个角色可取得同一部分。modes描述途径：visual看到、auditory听到、bodily身体接触感受、reading阅读、internal具体思想和内在感受、inferred依据已有信息推断、unspecified已明确取得而途径未说明。尚未明确取得的部分保留材料本身，获取关系列出有依据的角色。
完整示例（a=林岚，b=陈越，c=周宁）：
原文：林岚以前修过这座桥。此刻她和陈越站在桥头，周宁在墙后，只能听见他们的谈话。林岚想到备用绳索已断、自己还没来得及告诉同伴，担心贸然通过会出事；她收起地图，平静地说：“今天先在这里扎营，明早再走。”陈越看见她收起地图，听见安排，心里猜测她可能还有顾虑，随即点头说：“好，我去拿帐篷。”周宁在墙后听见了两人的话。
这一段放在同一个material。公开动作和话语在此分开，是因为墙后听众只取得话语；若取得范围一致，附带动作语气可随言行一起保留。示例material：
{"parts":[{"subjects":[{"entity":"a","roles":["described"]}],"forms":["narration"],"about_time":["past"],"content":"{{a}}以前修过这座桥。"},{"subjects":[{"entity":"a","roles":["thinker"]}],"forms":["thought"],"about_time":["current"],"content":"{{a}}想到备用绳索已断、自己尚未告知同伴，担心贸然通过会出事。"},{"subjects":[{"entity":"a","roles":["performer"]}],"forms":["action"],"about_time":["current"],"content":"{{a}}收起地图。"},{"subjects":[{"entity":"a","roles":["performer"]}],"forms":["speech"],"about_time":["current"],"content":"{{a}}平静地说：“今天先在这里扎营，明早再走。”"},{"subjects":[{"entity":"b","roles":["thinker"]}],"forms":["thought"],"about_time":["current"],"content":"{{b}}根据{{a}}收起地图和扎营安排，猜测她可能还有顾虑。"},{"subjects":[{"entity":"b","roles":["performer"]}],"forms":["action"],"about_time":["current"],"content":"{{b}}点头。"},{"subjects":[{"entity":"b","roles":["performer"]}],"forms":["speech"],"about_time":["current"],"content":"{{b}}说：“好，我去拿帐篷。”"}],"got_by":[{"observer":"a","parts":[1],"modes":["internal"]},{"observer":"b","parts":[2],"modes":["visual"]},{"observer":"b","parts":[3],"modes":["auditory"]},{"observer":"b","parts":[4],"modes":["internal","inferred"]},{"observer":"a","parts":[5],"modes":["visual"]},{"observer":"a","parts":[6],"modes":["auditory"]},{"observer":"c","parts":[3,6],"modes":["auditory"]}]}
解读：part0是作者交代的过去背景，暂存系统材料；part1是林岚的具体理由；陈越取得动作和安排后形成自己的推测，保留为part4；周宁取得part3和part6的发言。共同交互由material保存，取得范围由part选择表达。这里的局部位置仅服务本段引用，人物和部分数量随输入展开。内容保持原意，引语保留原称呼，叙述人物用{{实体id}}。
输出JSON {"scenes":[{"scene":"场景id","episodes":[{"segments":[{"sources":["passage id"],"materials":[{"parts":[{"subjects":[{"entity":"实体id","roles":["performer/thinker/described中的适用项"]}],"forms":["speech/action/thought/narration/uncertain中的适用项"],"about_time":["current/past/future/hypothetical/unknown中的适用项"],"content":"本部分保义内容"}],"got_by":[{"observer":"实体id","parts":[0],"modes":["visual/auditory/bodily/reading/internal/inferred/unspecified中的适用项"]}]}]}]}]}]}。
同段可连续展开多个material，局部parts位置从0重新开始。回忆内容标past，当前回想仍在当前交互位置。编号、出处、字符位置、存储和版本由本地完成。"""

def accept(archive,data):
    translated=deepcopy(data); groups=[]
    for sc in translated['scenes']:
        ordinal=0; saved=[]
        for ep in sc['episodes']:
            for seg in ep['segments']:
                flat=[]
                for material in seg['materials']:
                    if set(material)!={'parts','got_by'} or not material['parts']:
                        raise ValueError('material parts')
                    parts=material['parts']
                    for part in parts:
                        if set(part)!={'subjects','forms','about_time','content'}:
                            raise ValueError('part fields')
                        part['got_by']=[]
                    for edge in material['got_by']:
                        if set(edge)!={'observer','parts','modes'}:raise ValueError('part selection fields')
                        indices=edge['parts']
                        if not isinstance(indices,list) or not indices or any(type(i) is not int or not 0<=i<len(parts) for i in indices) or len(set(indices))!=len(indices):
                            raise ValueError('part selection')
                        for i in indices:
                            got=parts[i]['got_by']; old=next((g for g in got if g['observer']==edge['observer']),None)
                            if old:old['modes']=list(dict.fromkeys(old['modes']+edge['modes']))
                            else:got.append(dict(observer=edge['observer'],modes=deepcopy(edge['modes'])))
                    saved.append(list(range(ordinal,ordinal+len(parts))))
                    ordinal+=len(parts);flat.extend(parts)
                seg['materials']=flat
        groups.append(saved)
    result=accept_information(archive,translated)
    result['schema']='second-pass-part-access-v9'
    for sc,saved in zip(result['scenes'],groups):
        sc['material_groups']=[]
        for n,indices in enumerate(saved):
            gid=f"{sc['id']}:m{n+1:03d}"
            keys=[]
            for i in indices:
                sc['scopes'][i]['material_group']=gid;keys.append(sc['scopes'][i]['id'])
            sc['material_groups'].append(dict(id=gid,parts=keys))
    return result

def project(scene,observer):
    """Only explicitly selected text; evidence and other people's parts stay local."""
    result=[]
    for group in scene['material_groups']:
        parts=[]
        for s in scene['scopes']:
            modes=[m for a in s['acquisitions'] if a['observer']==observer for m in a['modes']]
            if s['id'] in group['parts'] and modes:
                parts.append(dict(id=s['id'],subjects=deepcopy(s['subjects']),content=s['content'],forms=s['forms'],about_time=s['about_time'],modes=list(dict.fromkeys(modes))))
        if parts:result.append(dict(material_group=group['id'],parts=parts))
    return result
