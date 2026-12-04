"""Inline acquisition; local-only indexing with the existing export contract."""
from copy import deepcopy
from .second_pass_local_thought import accept as accept_indexed, project, prepare

SYSTEM = '你是故事外的案件分析员，完成第二轮材料整理。entities用于系统人物定位，scenes的context/time_notes给场景时间，passages是连续原文及来源id。\n沿交互推进组织episodes、segments和materials，segment关联原文，一份material保存连续的一段内容。其parts展开有意义的内容，每个part就近带got_by，直接说明谁通过什么途径取得本部分的完整意思。相连的私人理由、公开宣布和他人回应仍在同一个material中，各自的part记录各自的取得者。附带动作、神态、语气在取得范围一致时随言行保存，详略围绕重要提议、回应、具体思想、决定和变化。\n每个part有subjects、forms、about_time、content、got_by。subjects标performer实施言行、thinker持有具体思想推论、described背景涉及人物，可多人或为空。第三人称叙述也可承载角色思想，结合上下文判断；推论保留某角色推测的性质。\n纯思想部分用forms=["thought"]和thinker一次标清归属，人物自身internal取得由本地建立。got_by填写其余有原文依据的取得者，包含直接对话对象及实际在场听众、动作观察者、转述接收者。作者背景的described仅表示涉及谁，背景获知依据另外判断。尚未明确取得者时got_by为空，内容仍保留。\ngot_by每项只填observer和modes。途径可多选：visual看到、auditory听到、bodily身体接触感受、reading阅读、inferred根据已有信息推断、unspecified明确取得但途径未说明。同一个part可供多人取得，每人的途径就近记录。编号和跨项关系表由本地生成。\n完整示例（a=林岚，b=陈越，c=周宁）：\n原文：林岚以前修过这座桥。此刻她和陈越站在桥头，周宁在墙后，只能听见他们的谈话。林岚想到备用绳索已断、自己还没来得及告诉同伴，担心贸然通过会出事；她收起地图，平静地说：“今天先在这里扎营，明早再走。”陈越看见她收起地图，听见安排，心里猜测她可能还有顾虑，随即点头说：“好，我去拿帐篷。”周宁在墙后听见了两人的话。\n同一material保存这段交互，墙后角色只取得两次发言，在场角色可取得对应动作；私人理由和人物推论由thinker归属，本地建立自身取得。示例material：\n{"parts":[{"subjects":[{"entity":"a","roles":["described"]}],"forms":["narration"],"about_time":["past"],"content":"{{a}}以前修过这座桥。","got_by":[]},{"subjects":[{"entity":"a","roles":["thinker"]}],"forms":["thought"],"about_time":["current"],"content":"{{a}}想到备用绳索已断、自己尚未告知同伴，担心贸然通过会出事。","got_by":[]},{"subjects":[{"entity":"a","roles":["performer"]}],"forms":["action"],"about_time":["current"],"content":"{{a}}收起地图。","got_by":[{"observer":"b","modes":["visual"]}]},{"subjects":[{"entity":"a","roles":["performer"]}],"forms":["speech"],"about_time":["current"],"content":"{{a}}平静地说：“今天先在这里扎营，明早再走。”","got_by":[{"observer":"b","modes":["auditory"]},{"observer":"c","modes":["auditory"]}]},{"subjects":[{"entity":"b","roles":["thinker"]}],"forms":["thought"],"about_time":["current"],"content":"{{b}}根据{{a}}收起地图和扎营安排，猜测她可能还有顾虑。","got_by":[]},{"subjects":[{"entity":"b","roles":["performer"]}],"forms":["action"],"about_time":["current"],"content":"{{b}}点头。","got_by":[{"observer":"a","modes":["visual"]}]},{"subjects":[{"entity":"b","roles":["performer"]}],"forms":["speech"],"about_time":["current"],"content":"{{b}}说：“好，我去拿帐篷。”","got_by":[{"observer":"a","modes":["auditory"]},{"observer":"c","modes":["auditory"]}]}]}\n输出JSON {"scenes":[{"scene":"场景id","episodes":[{"segments":[{"sources":["passage id"],"materials":[{"parts":[{"subjects":[{"entity":"实体id","roles":["performer/thinker/described中的适用项"]}],"forms":["speech/action/thought/narration/uncertain中的适用项"],"about_time":["current/past/future/hypothetical/unknown中的适用项"],"content":"本部分保义内容","got_by":[{"observer":"实体id","modes":["visual/auditory/bodily/reading/inferred/unspecified中的适用项"]}]}]}]}]}]}。\n叙述人物用{{实体id}}，引语保留原称呼。回忆内容标past，当前回想仍在当前交互位置。具体出处、字符位置、存储和版本由本地完成。'
EXAMPLE_MATERIAL = {'parts': [{'subjects': [{'entity': 'a', 'roles': ['described']}], 'forms': ['narration'], 'about_time': ['past'], 'content': '{{a}}以前修过这座桥。', 'got_by': []}, {'subjects': [{'entity': 'a', 'roles': ['thinker']}], 'forms': ['thought'], 'about_time': ['current'], 'content': '{{a}}想到备用绳索已断、自己尚未告知同伴，担心贸然通过会出事。', 'got_by': []}, {'subjects': [{'entity': 'a', 'roles': ['performer']}], 'forms': ['action'], 'about_time': ['current'], 'content': '{{a}}收起地图。', 'got_by': [{'observer': 'b', 'modes': ['visual']}]}, {'subjects': [{'entity': 'a', 'roles': ['performer']}], 'forms': ['speech'], 'about_time': ['current'], 'content': '{{a}}平静地说：“今天先在这里扎营，明早再走。”', 'got_by': [{'observer': 'b', 'modes': ['auditory']}, {'observer': 'c', 'modes': ['auditory']}]}, {'subjects': [{'entity': 'b', 'roles': ['thinker']}], 'forms': ['thought'], 'about_time': ['current'], 'content': '{{b}}根据{{a}}收起地图和扎营安排，猜测她可能还有顾虑。', 'got_by': []}, {'subjects': [{'entity': 'b', 'roles': ['performer']}], 'forms': ['action'], 'about_time': ['current'], 'content': '{{b}}点头。', 'got_by': [{'observer': 'a', 'modes': ['visual']}]}, {'subjects': [{'entity': 'b', 'roles': ['performer']}], 'forms': ['speech'], 'about_time': ['current'], 'content': '{{b}}说：“好，我去拿帐篷。”', 'got_by': [{'observer': 'a', 'modes': ['auditory']}, {'observer': 'c', 'modes': ['auditory']}]}]}
EXAMPLE_SOURCE = '林岚以前修过这座桥。此刻她和陈越站在桥头，周宁在墙后，只能听见他们的谈话。林岚想到备用绳索已断、自己还没来得及告诉同伴，担心贸然通过会出事；她收起地图，平静地说：“今天先在这里扎营，明早再走。”陈越看见她收起地图，听见安排，心里猜测她可能还有顾虑，随即点头说：“好，我去拿帐篷。”周宁在墙后听见了两人的话。'

def inline_legacy(data):
    """Lossless diagnostic migration; preserves even incorrect model selections."""
    result=deepcopy(data)
    for scene in result['scenes']:
        for ep in scene['episodes']:
            for seg in ep['segments']:
                for material in seg['materials']:
                    edges=material.pop('got_by')
                    for i,part in enumerate(material['parts']):
                        part['got_by']=[dict(observer=e['observer'],modes=deepcopy(e['modes'])) for e in edges if i in e['parts']]
    return result

def accept(archive,data):
    indexed=deepcopy(data)
    for scene in indexed['scenes']:
        for ep in scene['episodes']:
            for seg in ep['segments']:
                for material in seg['materials']:
                    if set(material)!={'parts'}:raise ValueError('inline material fields')
                    edges=[]
                    for i,part in enumerate(material['parts']):
                        if set(part)!={'subjects','forms','about_time','content','got_by'}:raise ValueError('inline part fields')
                        for edge in part.pop('got_by'):
                            if set(edge)!={'observer','modes'}:raise ValueError('inline acquisition fields')
                            edges.append(dict(observer=edge['observer'],modes=deepcopy(edge['modes']),parts=[i]))
                    material['got_by']=edges
    result=accept_indexed(archive,indexed)
    result['schema']='second-pass-inline-acquisition-v12'
    return result
