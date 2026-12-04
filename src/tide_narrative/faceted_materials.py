"""One experience, independently referenced facets and recipient delivery."""
from copy import deepcopy
from . import contract_materials as core
from . import acquisition_context as delivery

SYSTEM=core.SYSTEM.replace(
 '每个完整经历可有多个同group记录。记录中区分动作主体、动作对象、说话者、说给谁，以及谁在相信/转述该内容。正文去修辞但保留程度、否定、猜测和原话。',
 '''records在本合同中是经历的切面，不是独立事件。一次完整表达/反馈的各切面使用同一个group，不机械地逐句换group。分别整理其私人心理、外显动作/神态、实际话语；只有不同获取范围需要区分才拆切面，不为每个形容词拆一条。
thought表示当事人内在的想法、思考过程、回忆与猜测；action表示外部行为，expression表示可感知的神态/语气。一个切面的content只能包含同一获取性质的内容，内心过程不塞进action。原文说同时进行不表示旁人同时获知。自己的内心与说出的自述不同：后者是speech，别人可以听到自述，但不是直接读心。
保留原文明确表达的内容，不以“看起来在想”替换原文明写的内心，也不额外制造思考的外显动作。私人心理与公开表达可在同group中并存，共同回指完整经历。记录区分动作对象、收件人和所提及的人。''')
ACQUISITION=delivery.SYSTEM.replace('records是待判断人物是否实际接触的经历记录','records是完整经历中可分别引用的切面，group连接同一次经历').replace('任务只是选择原记录','任务只选择本角色record_ids列出的切面；同group中有一项可见不代表整组可见。任务只是选择原记录')
decode=delivery.decode

def accept_system(p,d):
    result=core.accept_system(p,d);groups={}
    for r in result['records']:groups.setdefault(r['group'],[]).append(r['id'])
    result['experiences']=groups;result['schema']='faceted-materials-v1'
    return result

def acquisition_packet(s):
    p=delivery.packet(s)
    p['experiences']=deepcopy(s['experiences'])
    for task in p['tasks'].values():
        task['record_ids']=[rid for rid in task['record_ids'] if p['records'][rid]['kind']!='thought' or p['records'][rid]['subject']==task['actor']]
    p['contract']='facet-acquisition-v1'
    return p

def accept_acquisition(p,d):
    if isinstance(d,dict) and set(d)=={'type','tasks'} and d['type']=='json_object':d=d['tasks']
    if isinstance(d,dict) and set(d)=={'tasks'}:d=d['tasks']
    if not isinstance(d,dict) or set(d)!=set(p['tasks']):raise ValueError('facet task coverage')
    internal=deepcopy(p);expanded={};not_assigned={}
    for k,t in p['tasks'].items():
        if not isinstance(d[k],dict) or set(d[k])!=set(t['record_ids']):raise ValueError('facet key coverage')
        excluded=set(p['records'])-set(t['record_ids']);not_assigned[t['actor']]=sorted(excluded)
        expanded[k]={**d[k],**{rid:'unestablished' for rid in excluded}}
        internal['tasks'][k]['record_ids']=list(p['records'])
    result=delivery.accept(internal,expanded)
    for actor,excluded in not_assigned.items():result['unestablished'][actor]=[r for r in result['unestablished'][actor] if r not in excluded]
    result['not_assigned']=not_assigned;result['bindings']=deepcopy(p['tasks'])
    result['experience_views']={}
    for actor,cards in result['cards'].items():
        groups={}
        for c in cards:groups.setdefault(c['group'],[]).append(c['record'])
        result['experience_views'][actor]=groups
    result['transport']='facet-acquisition-v1'
    return result
