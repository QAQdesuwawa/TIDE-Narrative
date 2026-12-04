"""Third-stage acquisition only. Reuse source-range validation, not role inference."""
from copy import deepcopy
from .overlapping_mapping import accept as validate_projections


SYSTEM='''你是故事外的材料获取核对员，不扮演角色。输入是已经整理好的完整经历、范围、原文和时间说明。沿用编号、人物身份、言行思想分类，不重新拆分或总结经历，不再判断回应或因果关系。
本轮只判断每个角色实际获得哪些内容。原文中的公开言行可由当时在场者获取；自己经历的具体思想可以self，旁人不得取得没说出口的内容。系统叙述和真名不自动成为人物所知；公开部分谈及过去也仍可被听到。forms可多选，只取得混合范围中的公开部分时用excerpts。关系连起来不代表知情传播。
输出JSON {"events":[{"scope":"已有范围ID","acquisitions":[{"recipients":["角色ID"],"modes":["self/heard/seen/understood"],"selection":"full/excerpts","excerpts":[{"text":"本范围原文中的连续片段","content":"仅实际获取的内容"}]}],"unestablished":["无依据确认获取的角色ID"]}]}。
每个范围一次。每个角色要么出现在获取组，要么列入unestablished；后者仅指本次材料没证明，不是断言角色不知道。一个角色可有多个获取方式。相同获取内容用接收者集合，不复制事件；有部分获取的角色不再列整条unestablished。
full复用该范围content，不另写正文；若共享正文有不应交付的心理解释、系统真名或背景，就选excerpts。excerpts.text逐字定位原文，content用{{实体ID}}回指人物，保留引语原称呼，不把系统真名或后来称号填进早先人物认知。实体ID只是系统定位，不是角色知道真名。不要重写引语或补造思想。
神态语气等可随完整经历保留，不追求逐个细枝末节新建获取；重要提议、回应、条件变化和具体思想要保住。场景/时间解释供定位，原文为依据；未知时间不补秒数，记忆中的过去事件和当下想起分清。只输出获取关系，不输出新的角色心理数值。'''


def accept(packet,data):
    if not isinstance(data,dict) or set(data)!={'events'} or not isinstance(data['events'],list):
        raise ValueError('acquisition review shape')
    adapted=[]
    for row in data['events']:
        if set(row)!={'scope','acquisitions','unestablished'}:
            raise ValueError('acquisition review fields')
        adapted.append(dict(deepcopy(row),participants=[],performers=[],directed_to=None,links=[]))
    # Reuse only the established projection/source-span validator. These empty
    # placeholders are not semantic role decisions and are never exported.
    result=validate_projections(packet,dict(events=adapted))
    for key in ('role_edges','discourse_edges'):result.pop(key)
    result['schema']='acquisition-review-v1'
    result['roles_reviewed']=False
    result['relations_reviewed']=False
    return result


# Keep the unchanged responsibility preamble and give tasks their own schema.
KEYED_SYSTEM_V1=SYSTEM[:SYSTEM.index('输出JSON')]+'''
输入acquisition_tasks是本地列好的唯一待办表。每个任务target_scope指向一个内容范围，scene是阅读上下文的位置，不是待判对象。逐任务读取该范围及所在场景原文，只判断这一范围的实际获取。不能把整段场景当成每个人都获得的内容。
输出JSON {"tasks":{"A001":{"acquisitions":[{"recipients":["角色ID"],"modes":["self/heard/seen/understood"],"selection":"full/excerpts","excerpts":[{"text":"本范围原文连续片段","content":"仅取得内容"}]}],"unestablished":["角色ID"]}}}。
每个任务回答一次，不重新填写scope或scene。每个角色出现于获取组或unestablished，后者表示材料没证明，不等于不知道。同人可多种方式；相同获取可合并接收者。
full复用目标范围content；混合私人思想、系统真名或背景不能整体交给旁人，选excerpts，仅摘该范围原文。content用{{实体ID}}定位参与者，保留引语原称呼；系统ID不表示人物知其真名。不得改写原话或补造思想。公开内容即使谈过去也可被听到。已有分类不重写，私人具体思想只属本人；普通附带表现不用另拆。
只判acquisition_tasks中的范围。编号和来源由本地绑定，不建立新事件或内容关系。'''


KEYED_SYSTEM_OVERRESTRICTIVE = """你是故事外的案件分析员，本轮负责从已整理经历中核对各角色实际获取的内容，不代入任何角色。

输入与职责
units是原文，entities是系统人物索引，scenes组织完整经历，scope是可引用的材料范围。一个范围可同时写言行、未说出的理由、背景；这些内容一起存储，不表示一起传给在场者。forms是粗分类参考，不是获取许可，也可能不完备。保持输入经历、编号与原文不变，你负责的是每位接收者的交付范围，不负责重拆事件、建立因果或推算心理数值。
acquisition_tasks本地列出本轮待核范围；通过target_scope找到完整内容，并阅读所在场景的原文来确定谁在场、谁说话以及哪些内容实际表达了。场景上下文用来理解，不自动变成本任务的交付正文。

判断一次获取
以每位接收者为单位，区分其自身经历、听到的表达、看到的表现和根据公开信息理解的结果。self可包括自己的言行及具体思想；heard/seen只说明获取渠道，不能借渠道把同段的其他内容一起交付。understood是可依据公开信息形成的理解，不是取得作者写出的私人理由。人物名字或叙述者解释出现在系统材料里，不表示接收者知道。
先确定本角色实际能取得哪些内容，再选择交付方式：full意味着目标scope.content的全部内容原样可交付，不仅仅是其中某个动作发生了；只有整段都适合该角色时使用。excerpts表示取得部分内容，从目标范围的原文中选出对应片段，content只表达这部分经历。无需为此新建事件或重新分类整段。
例如一句经历同时有具体担忧和实际的公开回应，思考者可以保留完整经历，听众可以取得回应，二者仍指向同一原事件。反过来，“稍想后回答”若没有写具体未表达的想法，附带的停顿、神态、语气可随公开回应保留，不凭空补出秘密，也不逐词另建获取。语气、可见动作与具体思想按本次原文判断，不靠出现thought标签决定整段可见或不可见。
最后核对交付正文实际说了什么：局部引用及其转述不能重新带回未表达的理由、真名或背景；原话的“我”仍属于原说话者。引用原话不改称呼，转述用已有实体ID，不将系统身份写成角色已知称呼。自身获取也应保留自己实际说做的内容，而不只保留内心部分。

输出与完成范围
只返回JSON {"tasks":{"A001":{"acquisitions":[{"recipients":["角色ID"],"modes":["self/heard/seen/understood"],"selection":"full/excerpts","excerpts":[{"text":"目标范围原文中的连续片段","content":"实际交付的部分内容"}]}],"unestablished":["无依据确认获取的角色ID"]}}}。
任务ID直接用acquisition_tasks的键，不另造scope或scene编号。一个角色可有多种方式和片段；只有获取内容及方式相同才能合并接收者。full时excerpts为空，excerpts时可列多个片段。每个指定任务、每个输入角色均核对：能确认则给获取，材料没证明则列unestablished；这不等于断言不知道。部分获取者不再列整条未确认。没回答保留为没回答，本地不会代填。无需输出推理、补充故事或新增解释字段。
"""


KEYED_SYSTEM = """你是故事外的交互分析员。根据原文，把一段已经整理好的经历分配为各角色实际获得的内容，不扮演角色，不重写故事。

材料怎么读：units是原文，entities是系统人物索引；scenes保留完整经历，scope是其中一组相关内容。scope可以一起写言行、神态和具体内心理由，forms只是粗分类。一组内容共同存储，不代表每个人都获得全部。本轮只决定交付内容，不把这组经历拆成新的事件，也不改原编号或因果。

按正常的叙事语境理解公开交互：同场对话者能听到对方回答、看到对方公开表现，原文不必专门重复“他听见了”“她看见了”。主语、听众和在场情况从连续上下文判断。公开内容谈及过去仍可以听到。只有缺少获取依据时才用unestablished，不因同段带私人内容就否定可听可见的部分。

每个接收者可以获得不同内容：自身经历用self，听到表达用heard，看到表现用seen，依据公开互动理解结果用understood。方式可以多选，方式不是整段交付许可。
full是将目标scope.content完整交给该角色，包含其中的所有意思。excerpts是只交付原文中的一部分，content随选中的部分表达。具体内心理由和公开言行混合时，主体可保留全段，旁人仍保留可听可见的言行、语气和神态，用excerpts限定范围；不用把旁人整条列为未获知。没有具体内容的“略想后回答”可随公开表现保留，不必剥掉普通修饰或补造思想。
例如一人心里担忧误车，合上书对同伴说出发：其自身有完整经历，同伴取得合书及出发这句话，不因不知道担忧就丢掉公开互动，也不把担忧一起给同伴。具体交付依据当前原文，而非按词语或forms硬分类。自身取得的经历也包括自己实际说做的部分。

acquisition_tasks给出任务ID、target_scope及scene。阅读其原文上下文，只交付目标范围中的内容。输出JSON {"tasks":{"A001":{"acquisitions":[{"recipients":["角色ID"],"modes":["self/heard/seen/understood"],"selection":"full/excerpts","excerpts":[{"text":"目标范围原文的连续片段","content":"这部分可交付的内容"}]}],"unestablished":["无依据确认获取的角色ID"]}}}。
同内容、同方式的接收者可以成组；full的excerpts为空，excerpts可选多个片段。每个任务的每个输入角色都核对，已取得部分内容的不列整条unestablished；后者仅表示本材料未证明，并非断言角色不知道。只输出任务结果，不增加解释字段。
引用原话保留原词和说话者，转述用已有实体ID。系统能定位真名不代表角色知道该名字，叙述者的内心说明不变成旁人知道的理由。最终交付正文只表达选取的内容，不在转述时补回未交付部分。
"""


def focused_packet(packet, scope_ids):
    """Select review work locally, preserving full scene source and original scopes."""
    requested=set(scope_ids)
    available={s['id'] for scene in packet['scenes'] for s in scene['scopes']}
    if not requested or not requested<=available:
        raise ValueError('unknown or empty acquisition scope selection')
    result=deepcopy(packet)
    result.pop('acquisition_tasks',None)
    scenes=[];unit_ids=set()
    for original in result['scenes']:
        selected=[scope for scope in original['scopes'] if scope['id'] in requested]
        if selected:
            if 'units' in result and (not original.get('units') or not set(original['units'])<={u['id'] for u in result['units']}):
                raise ValueError('missing scene source context')
            unit_ids.update(original.get('units',[]))
            scenes.append(dict(original,scopes=selected))
    result['scenes']=scenes
    if 'units' in result:
        result['units']=[u for u in result['units'] if u['id'] in unit_ids]
    return keyed_packet(result)


def keyed_packet(packet):
    result=deepcopy(packet)
    result['acquisition_tasks']={}
    for scene in result['scenes']:
        for scope in scene['scopes']:
            task=f"A{len(result['acquisition_tasks'])+1:03d}"
            result['acquisition_tasks'][task]=dict(target_scope=scope['id'],scene=scene['id'])
    return result


def accept_keyed(packet,data):
    tasks=packet['acquisition_tasks']
    if not isinstance(data,dict) or set(data)!={'tasks'} or not isinstance(data['tasks'],dict) or not set(data['tasks'])<=set(tasks):
        raise ValueError('acquisition task identifiers')
    events=[];missing=[]
    for tid,task in tasks.items():
        if tid not in data['tasks']:
            missing.append(tid);row=dict(acquisitions=[],unestablished=[])
        else:
            row=data['tasks'][tid]
            if set(row)!={'acquisitions','unestablished'}:raise ValueError('acquisition task fields')
        events.append(dict(row,scope=task['target_scope']))
    result=accept(packet,dict(events=events))
    result['missing_tasks']=missing
    return result
# Explicit versioned entry points; legacy keyed packets remain readable.
from .bound_acquisition import build_packet as bound_packet, accept as accept_bound
# Source-selection contract: no model-authored quotation or identity prose.
from .bound_acquisition import accept_selection as accept_bound_selection, render_selected
from .bound_acquisition import SYSTEM_SELECTION as BOUND_SELECTION_SYSTEM
