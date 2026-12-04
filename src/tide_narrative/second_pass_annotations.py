"""Annotate immutable existing passages; no model-written system body."""
import copy
import hashlib
import re

SYSTEM = """你是故事外的案件分析员。这是第二轮主体和信息取得标注。第一轮已提供整章场景、时间阶段与对应原文；你的任务是阅读完整上下文，直接在已有passages文字上标出谁做、谁说、谁想，以及各角色实际取得哪部分。完整文字和时间记录由本地保存，你返回标注结果。
处理全部scenes到末尾，保住重要提议、回应、决定、具体思想、过去背景与环境变化。同一完整交互中的片段可持续展开。好的粒度以信息差为准：取得者相同的连续动作、台词及语气可以放一起；私人理由与公开表达取得者不同，分别选范围，仍放在同一交互。轻微神态无需逐个展开。
输入entities只是系统实体索引，不代表人物互相知道真名。context和phases用于理解时间与语义，passages提供待标文字。场景环境也是可标主体，使用该scene的environment_subject。
每个【标注】选择一个passage来源和一个原样连续范围。范围可为全段（该段全部文字）或原文连续片段，同段可有多个范围。片段边界由你判断，本地定位字符、生成编号、保留全文和阶段。跨段表达可在同一【交互】下连续标多个来源。正文直接使用现有文字，人物原称呼和引语原样保留；主体另用实体ID标清。
主体格式：人物ID加performer/thinker/feeler/conscious/described，环境ID加environment。同一片段可多行主体。thinker为具体思想的所属者，feeler为感觉所属者；本地把该范围交给其所属者。performer说明实际行为者；described说明介绍谁，本身不授权取得。性质可多选speech/action/thought/feel/narration/uncertain。
取得者：人物ID加visual/auditory/internal/reading/inferred/feel/unspecified，可多行、多途径。此角色得到的是所选范围文字及主体归属；取得方式说明如何得到，不再从文字里过滤一次。自己的公开表达与行为同样标取得者internal。thinker/feeler自己的该范围本地绑定，可只写其他取得者。取得：未建立表示没有额外确认的取得者，系统记录仍保留；未建立不是判断角色不知道。
用上下文理解省略的说话者及听众，保留说法归属。作者介绍的背景和角色具体思想按其语义归属保留；旁人在场取得的公开部分单独选范围，这样人物取到的文字与原文信息差一致。
例：输入u1为“甲担心信被发现，笑着对乙说：明天再谈。”；实体a甲、b乙。
【交互】
【标注】
来源：u1
范围：担心信被发现
主体：a thinker
性质：thought
取得：未建立
【标注】
来源：u1
范围：笑着对乙说：明天再谈。
主体：a performer
性质：speech,action
取得者：a internal
取得者：b visual,auditory
【完成】
本地保留u1全文，甲得到自己的想法和表达，乙得到表达，前后联系留在交互内。示例展示格式；实际任务覆盖输入整章，按现有时间阶段往下处理所有场景，最后仅一次【完成】。【交互】只是分组标记，下面直接开始【标注】。
"""
ROLES={'performer','thinker','feeler','conscious','described','environment'}
MODES={'visual','auditory','internal','reading','inferred','feel','unspecified','bodily'}
KINDS={'speech','action','thought','feel','narration','uncertain'}

def accept(archive, text):
    units={u['id']:u for u in archive['units']}
    entities={e['id'] for e in archive['entities']}
    scenes=archive['scenes']
    # The input packet carries the authoritative phase map, attached locally.
    packet=archive.get('annotation_packet', {})
    memberships={}
    envs=set()
    for scene in packet.get('scenes',[]):
        envs.add(scene['environment_subject'])
        for passage in scene['passages']:
            memberships[passage['id']]={'scene':scene['id'], 'phases':[copy.deepcopy(p) for p in scene['phases'] if passage['id'] in p.get('units',[])]}
    rows=[];current=None;group=0;done=False
    def finish():
        nonlocal current
        if current is not None:
            if not all(k in current for k in ('source','range','kinds')) or not current['subjects'] or not current['decision']:
                raise ValueError('incomplete annotation')
            rows.append(current);current=None
    nonempty=[line.strip() for line in text.splitlines() if line.strip()]
    if not nonempty or nonempty[-1]!='【完成】':raise ValueError('missing terminal completion')
    for raw in text.splitlines():
        line=raw.strip()
        if not line:continue
        if line=='【交互】':finish();group+=1
        elif line=='【标注】':
            finish();current={'subjects':[],'recipients':[],'decision':False,'group':group}
        elif line=='【完成】':finish();done=True
        else:
            if current is None:raise ValueError('field outside annotation')
            key,sep,value=line.partition('：')
            if not sep:raise ValueError('invalid field')
            value=value.strip()
            simple={'来源':'source','范围':'range','性质':'kinds'}
            if key in simple:
                target=simple[key]
                if target in current:raise ValueError('duplicate field')
                current[target]=value
            elif key in ('取得','取得者') and value=='未建立':current['decision']=True
            elif key in ('主体','取得者'):
                ident,roles=value.split(maxsplit=1)
                tags=[x.strip() for x in re.split('[,，]',roles)]
                allowed=ROLES if key=='主体' else MODES
                if not set(tags)<=allowed:raise ValueError('invalid role/mode: '+value)
                if ident not in entities and not (key=='主体' and ident in envs and tags==['environment']):raise ValueError('unknown entity: '+ident)
                current['subjects' if key=='主体' else 'recipients'].append({'entity':ident,'roles' if key=='主体' else 'modes':tags})
                if key=='取得者':current['decision']=True
            elif key=='取得' and value=='未建立':current['decision']=True
            else:raise ValueError('unknown field: '+key)
    if not done:raise ValueError('missing completion')
    annotations=[]
    for row in rows:
        source=row['source']
        if source not in units:raise ValueError('unknown source: '+source)
        original=units[source]['text']
        selected=original if row['range']=='全段' else row['range']
        start=original.find(selected)
        if not selected or start<0 or original.find(selected,start+1)>=0:raise ValueError('nonunique or missing exact range: '+source+' '+selected[:45])
        kinds=[x.strip() for x in re.split('[,，]',row['kinds'])]
        if not set(kinds)<=KINDS:raise ValueError('invalid kinds')
        end=start+len(selected)
        key=hashlib.sha256((source+'|'+original+'|'+str(start)+'|'+str(end)).encode()).hexdigest()[:20]
        recipients=copy.deepcopy(row['recipients'])
        for subject in row['subjects']:
            if set(subject['roles']) & {'thinker','feeler','conscious'}:
                recipients.append({'entity':subject['entity'],'modes':['internal']})
        grants={}
        for recipient in recipients:grants.setdefault(recipient['entity'],set()).update(recipient['modes'])
        annotations.append({'id':'annotation:'+key,'source':source,'start':start,'end':end,'content':original[start:end], 'subjects':row['subjects'],'kinds':kinds,'interaction':row['group'], 'recipients':[{'entity':e,'modes':sorted(m)} for e,m in grants.items()], 'time_context':memberships.get(source,{})})
    order={u['id']:i for i,u in enumerate(archive['units'])}
    annotations.sort(key=lambda a:(order[a['source']],a['start']))
    return {'schema':'existing-material-annotations-v33','system_archive':copy.deepcopy(archive),'annotations':annotations,'unannotated_sources':[s for s in units if s not in {a['source'] for a in annotations}]}

def project_interactions(result, entity):
    return [{**{k:copy.deepcopy(a[k]) for k in ('id','source','start','end','content','subjects','kinds','interaction','time_context')},'modes':r['modes']} for a in result['annotations'] for r in a['recipients'] if r['entity']==entity]
