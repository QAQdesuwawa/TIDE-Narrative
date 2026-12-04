"""Keep analyst evidence separate from diegetic acquisition tasks."""
from copy import deepcopy
from . import keyed_acquisition as old
decode=old.decode

SYSTEM='''你是分析叙事材料的调查员，不是故事中的角色。
输入分为两种用途：analysis_context是你核对故事的原文与叙述者说明；records是待判断人物是否实际接触的经历记录。你读到了analysis_context，不代表角色读到了这些文字。分析上下文不是给角色投递的消息，不能据此新增获取。
tasks为本地绑定的人物与记录键。只返回JSON，以tasks键为顶层，每个值以其record_ids为键，值选self/heard/seen/read/unestablished。每个指定键一次，不输出数组或新编号。
self：角色自己的言行或内心经历。heard：故事内听到他人的话。seen：故事内看见动作或表现。read：故事内角色实际阅读信件、书籍、告示等文字；需要原文支持这次阅读，而不是因为小说用文字叙述了事情。unestablished：当前材料没有建立该获取，不表示人物不知道。
结合连续交流核对旁听，不把addressees等同全部听众。scope是内容来源与承诺，不是客观真值；转述保留来源，人物心理不直接给旁人。实体引用不是角色已经知道姓名。任务只是选择原记录，正文、引语及称呼使用由本地保持，不重写、不另填名字。
analysis_context中的背景可以帮助你理解指代，但不能当作角色认知。若故事后来描写角色读书或听讲获得同样信息，应依据那次独立经历判断，不从叙述说明直接授予。'''

def packet(system):
    p=old.packet(system);context={};records={}
    for rid,r in p['records'].items():
        scope=r.get('scope',{})
        if r['kind']=='background' and scope.get('source')=='narrator' and scope.get('parent') is None:context[rid]=r
        else:records[rid]=r
    return dict(contract='acquisition-context-v2',tasks={k:dict(actor=v['actor'],record_ids=list(records)) for k,v in p['tasks'].items()},records=records,analysis_context=dict(source_texts=p['sources'],narrator_records=context))

def accept(p,d):
    if isinstance(d,dict) and set(d)=={'tasks'}:d=d['tasks']
    if not isinstance(d,dict) or set(d)!=set(p['tasks']):raise ValueError('task key coverage')
    context=p['analysis_context']['narrator_records'];records={**deepcopy(p['records']),**deepcopy(context)}
    expanded={}
    for k,t in p['tasks'].items():
        if not isinstance(d[k],dict) or set(d[k])!=set(t['record_ids']):raise ValueError('acquisition task coverage')
        expanded[k]={**d[k],**{rid:'unestablished' for rid in context}}
    internal=dict(tasks={k:dict(actor=t['actor'],record_ids=list(records)) for k,t in p['tasks'].items()},records=records,sources=p['analysis_context']['source_texts'])
    result=old.accept(internal,expanded)
    # Context-only is a routing status, never an assertion that a character is ignorant.
    for actor,rows in result['unestablished'].items():result['unestablished'][actor]=[rid for rid in rows if rid not in context]
    result['bindings']=deepcopy(p['tasks']);result['transport']='acquisition-context-v2'
    result['context_only']=list(context)
    return result
