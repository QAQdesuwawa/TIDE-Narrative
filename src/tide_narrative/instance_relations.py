"""Off-story material/instance relations; no character memory realization."""
from copy import deepcopy
from .natural_experiences import acquisition_packet,model_packet,decode

SYSTEM='''模型是故事外的材料分析员，不扮演人物、不写个人记忆。records是已整理并定位到原文的系统材料，这一步不重新判它们是否值得保留，也不重新分类人物心理。
材料保留和信息获取是两件事。原文明写的行为、话语及描述始终保留；即使某个实例的获取关系未定，材料仍在。source_refs/evidence是材料出处，不表示所有实例看过原文，也不表示陈述内容必然为真。
subject标记行为/话语发出实例或状态所属实例，沿第一步保留。description的subject只作依附索引，不表示该实例说过这项描述；modifier_of.target明确描述行为还是实体，attachment_context列出相关记录ID，引用上下文即可，不用从孤立的形容词重建场景。作者描写的说话方式可以是可感知表现，不因为带有情绪词就自动变成不可获知的内心；也不从外显方式补造内心原因。
tasks的observer是待核对的信息接收实例，record_ids是待核对材料。保持场外视角，只判断原文和连续场景支持什么获取关系。共同对话、回应和同一行为的描述可共同作依据，不要求作者为每个修饰重复写“听见/看见”。不能仅因同组或同处就授予全部信息。
返回JSON {"observer_1":{"记录ID":"heard/seen/read/unestablished"}}，各指定键一次。heard表示原文支持听到话语或声音表现，seen表示看见行为或表现，read表示故事内实际阅读；unestablished仅指本次observer与该材料之间的获取未建立，不是否认描述、不代表不知道。参与事件不等于行为发出者，不需要subject/self选项。
speech仅以content原话为获取内容，系统完整predicate不随听话关系交付。description以自身描述内容为范围，不把父经历全给接收实例。未外露思考不授予其他实例，心理自述可登记听到但不升级为确定内心。听到不等于相信，知道称号不等于知道真名。
analysis_context仅供分析员核对来源，系统身份与作者背景不自动进入实例认知。scope（如有）保留陈述来源及态度，不代替获取关系。只返回关系选择，不重写材料、不输出推理或个人评价。'''

def packet(system):
    old=model_packet(acquisition_packet(system));tasks={};subjects=[]
    for rid,r in old['records'].items():
        if r['kind']!='description':continue
        # The legacy container carries defaults, not observations or judgments.
        # Do not present those defaults as already-established semantic evidence.
        r.pop('perception',None)
        r.pop('perceptual_description',None)
        r.pop('scope',None)  # inherited parent's scope, not this description's source
        r['modifier_of'].pop('perception',None)
        r['content']=system['semantic_records'][rid]['predicate']
        action=r['modifier_of']['action']
        r['attachment_context']=[other for other,b in system['action_bindings'].items() if b['action']==action and other!=rid]
        r['source_role']='description_from_source_text'
    for rid,r in old['records'].items():
        if r['subject'] is not None:
            subjects.append(dict(record=rid,entity=r['subject'],relation='record_subject'))
    for key,t in old['tasks'].items():
        tasks[key.replace('person_','observer_')]=dict(observer=t['actor'],record_ids=[rid for rid in t['record_ids'] if old['records'][rid]['subject']!=t['actor']])
    return dict(schema='instance-relations-v2',tasks=tasks,records=old['records'],subject_relations=subjects,experiences=old['experiences'],analysis_context=old['analysis_context'])

def accept(p,d):
    if isinstance(d,dict) and set(d)=={'type','tasks'} and d['type']=='json_object':d=d['tasks']
    if isinstance(d,dict) and set(d)=={'tasks'}:d=d['tasks']
    if not isinstance(d,dict) or set(d)!=set(p['tasks']):raise ValueError('relation task coverage')
    relations=[];unestablished=[];held=[]
    for key,t in p['tasks'].items():
        row=d[key]
        if not isinstance(row,dict) or set(row)!=set(t['record_ids']):raise ValueError('relation record coverage')
        for rid,mode in row.items():
            if mode not in {'heard','seen','read','unestablished'}:raise ValueError('relation mode')
            r=p['records'][rid];link=dict(observer=t['observer'],record=rid,mode=mode)
            if mode=='unestablished':unestablished.append(link);continue
            if r['kind'] in {'thought','background'}:
                held.append(dict(**link,reason='private/background is not a perceptual delivery'));continue
            relations.append(dict(**link,content_scope='utterance' if r['kind']=='speech' else 'description' if r['kind']=='description' else 'record',source_refs=deepcopy(r['source_refs'])))
    return dict(schema='instance-relations-v2',status='candidate',subject_relations=deepcopy(p['subject_relations']),acquisition_relations=relations,unestablished=unestablished,held=held,records=deepcopy(p['records']),analysis_context=deepcopy(p['analysis_context']),retention=dict(retained_record_ids=list(p['records']),acquisition_undetermined_pairs=len(unestablished),rule='acquisition decisions do not remove source materials'))
