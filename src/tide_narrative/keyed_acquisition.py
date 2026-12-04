"""Acquisition transport keyed by immutable actor/record binding, not array order."""
import json
from copy import deepcopy
from . import contract_materials as core

SYSTEM='''你只核对各角色实际获得了哪些记录。原文、实体指代和内容已经整理，不重写内容、不改姓名、不重新建实体。
records按记录ID索引。tasks每个键绑定接收角色；该任务的record_ids是需要逐项核对的固定记录键。
返回JSON，以tasks键为顶层，每个任务值为对象，以每个原record_id为键，值选self/heard/seen/read/unestablished。例如{"person_1":{"r1":"heard","r2":"unestablished"}}。所有任务与记录键均返回一次，不输出数组、描述或新编号。
自己做、说、想选self；实际听到话语选heard；看见动作表情选seen；读到选read。addressees是说给谁，不等于所有听众；根据连续原文判断有依据的旁听。作者背景不自动授予角色，私人心理不作为旁人的直接观察。没有建立获取选unestablished，不表示人物不知道。
scope表示来源对内容的承诺，获取转述仍保留其来源，不升级成目击事实。实体插槽只是系统定位，不表示知道真名。不要另外填写名字表，原话和称呼使用由本地沿选中的同一记录保留。'''

def packet(system):
    p=core.acquisition_packet(system)
    return dict(contract='keyed-acquisition-v1',tasks={k:dict(actor=a,record_ids=[r['id'] for r in p['records']]) for k,a in p['tasks'].items()},records={r['id']:deepcopy(r) for r in p['records']},sources=p['sources'])

def decode(text):
    def pairs(rows):
        out={}
        for k,v in rows:
            if k in out:raise ValueError('duplicate response key: '+k)
            out[k]=v
        return out
    return json.loads(text,object_pairs_hook=pairs)

def accept(p,d):
    if isinstance(d,dict) and set(d)=={'tasks'}:d=d['tasks']
    if not isinstance(d,dict) or set(d)!=set(p['tasks']):raise ValueError('task key coverage')
    order=list(p['records']);bound={};held=[]
    for key,task in p['tasks'].items():
        row=d[key]
        if not isinstance(row,dict):raise ValueError('record answers must be keyed, not positional')
        if set(row)!=set(task['record_ids']):raise ValueError('record key coverage')
        if set(task['record_ids'])!=set(order):raise ValueError('packet binding mismatch')
        bound[key]=[]
        for rid in order:
            r=p['records'][rid];mode=row[rid];reason=None
            if mode not in {'self','heard','seen','read','unestablished'}:raise ValueError('mode')
            if mode!='unestablished':
                if mode=='self' and task['actor']!=r['subject']:reason='self subject mismatch'
                elif r['kind']=='background' or (r['kind']=='thought' and mode!='self'):reason='private/background acquisition'
                elif mode=='heard' and r['kind']!='speech' and r.get('perception')!='auditory' and not (r['kind']=='description' and r.get('perceptual_description') is True):reason='heard without auditory evidence'
            if reason:held.append(dict(task=key,actor=task['actor'],record=rid,proposed_mode=mode,reason=reason))
            bound[key].append('unestablished' if reason else mode)
    original=dict(tasks={k:v['actor'] for k,v in p['tasks'].items()},records=[deepcopy(p['records'][rid]) for rid in order],sources=deepcopy(p['sources']))
    result=core.accept_acquisition(original,bound)
    result['transport']='keyed-acquisition-v1'
    result['bindings']=deepcopy(p['tasks'])
    result['held']=held
    # Rejected proposals are not statements of missing knowledge.
    for h in held:result['unestablished'][h['actor']].remove(h['record'])
    return result
