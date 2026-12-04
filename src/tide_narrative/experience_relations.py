"""Acquisition units follow existing actions, not every attached modifier."""
from copy import deepcopy
from . import instance_relations as prior
decode = prior.decode

SYSTEM = '''你是故事外的材料分析员，不代入人物。输入是已定位原文的系统材料，entities所指身份不等于角色知道真名。保持原内容，不重写记忆、不推相信或评价。
一次任务核对一个observer如何获得一段行为中的内容。units按已有行为绑定组织：content_records是话语或行为内容，attached_descriptions是该经历的附带描述。描述始终留在系统经历中，不是每个修饰都要另判断一次获取的事件。
重点核对说出的话和实际表现。没有具体思想内容、附带于言行的思索，是这次表达过程的描述，可以随交流被旁人察觉，不必另拆事件；看到在思索不等于知道在想什么。明确写出的未说出口思想保持内部归属，不从台词补思想。语气、神态等原文明写的表现可以随这次交流登记，描述不必唯一归为心理或感官，也不由此推断内部原因。
每个task包含units，按原键返回JSON {"observer_1":{"行为ID":{"content":{"记录ID":"heard/seen/read/unestablished"},"descriptions":{"选中的描述ID":"heard/seen/read"}}}}。content只填写content_records指定键，空列表对应空对象{}；descriptions只选择attached_descriptions里的可感知描述，可为空，不要求逐个描述答题。subject_context列出同一行为中该observer自己说过的话，仅供上下文，本地已绑定主体，不是获取任务。一个单元可以只核对对象描述而不核对该observer自己的话。未选择不意味着描述被删除或人物不知道。
结合连续场景、接收对象、回应和描述判断：heard是听到原话或声音表现，seen是看到表现，read是故事内阅读，unestablished是本材料未建立获取。不能因为分析员读到原文、人物在场或话语被听到，就把整段交付给角色。
speech只交付content原话，不交付系统predicate或整段原文。description只交付自身内容，不携带父行为其他部分。谁说、说给谁、谁旁听分别按记录和当前observer理解。引语我/你仍依说话者和原接收者，不随任务切换改变。心理自述可以被听到，但不成为确定内心。系统背景、真名和原文出处仅供分析，不自动成为角色知识。只输出关系JSON。'''


def packet(system):
    p = prior.packet(system)
    tasks = {}
    for key, task in p['tasks'].items():
        units = {}
        for rid in task['record_ids']:
            r = p['records'][rid]
            action = (r['modifier_of']['action'] if r['kind'] == 'description'
                      else system['action_bindings'][rid]['action'])
            unit = units.setdefault(action, dict(content_records=[], attached_descriptions=[]))
            unit['attached_descriptions' if r['kind'] == 'description' else 'content_records'].append(rid)
        tasks[key] = dict(observer=task['observer'], units=units)
        for action, unit in units.items():
            unit['subject_context'] = [rid for rid, r in p['records'].items()
                                       if r['kind'] == 'speech' and r['subject'] == task['observer']
                                       and system['action_bindings'][rid]['action'] == action]
    p.update(schema='experience-relations-v2', tasks=tasks)
    return p


def accept(p, d):
    if isinstance(d, dict) and set(d) == {'tasks'}:
        d = d['tasks']
    if not isinstance(d, dict) or set(d) != set(p['tasks']):
        raise ValueError('experience task coverage')
    flat = {}; legacy = deepcopy(p); omitted = []; redundant = []
    for key, task in p['tasks'].items():
        if not isinstance(d[key], dict) or set(d[key]) != set(task['units']):
            raise ValueError('experience unit coverage')
        flat[key] = {}; ids = []
        for action, unit in task['units'].items():
            row = d[key][action]
            if not isinstance(row, dict) or set(row) != {'content', 'descriptions'}:
                raise ValueError('experience decision fields')
            if not isinstance(row['content'], dict) or not set(unit['content_records']) <= set(row['content']):
                raise ValueError('experience content coverage')
            extra = set(row['content']) - set(unit['content_records'])
            if not extra <= set(unit.get('subject_context', [])):
                raise ValueError('experience content outside task')
            for rid in sorted(extra):
                r = p['records'][rid]
                if r['kind'] != 'speech' or r['subject'] != task['observer']:
                    raise ValueError('invalid subject context')
                if row['content'][rid] not in {'heard', 'seen', 'read', 'unestablished'}:
                    raise ValueError('relation mode')
                redundant.append(dict(observer=task['observer'], record=rid, action=action,
                                      proposed_mode=row['content'][rid], reason='already bound speech subject; not an acquisition task'))
            selected = row['descriptions']
            if not isinstance(selected, dict) or not set(selected) <= set(unit['attached_descriptions']):
                raise ValueError('description belongs to another experience')
            if any(v not in {'heard', 'seen', 'read'} for v in selected.values()):
                raise ValueError('description acquisition mode')
            flat[key].update({rid: row['content'][rid] for rid in unit['content_records']}); flat[key].update(selected)
            ids.extend(unit['content_records']); ids.extend(selected)
            omitted.extend(dict(observer=task['observer'], record=rid, action=action)
                           for rid in unit['attached_descriptions'] if rid not in selected)
        legacy['tasks'][key] = dict(observer=task['observer'], record_ids=ids)
    result = prior.accept(legacy, flat)
    result.update(schema=p['schema'], experiences=deepcopy(p['experiences']),
                  unselected_descriptions=omitted, redundant_subject_proposals=redundant)
    return result
