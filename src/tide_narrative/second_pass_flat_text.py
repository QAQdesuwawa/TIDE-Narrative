"""Flat semantic records -> versioned local archive. No semantic guessing."""
from copy import deepcopy
from .second_pass_inline_acquisition import accept as accept_inline, project, prepare

START={'【新段】':True,'【续段】':False}
END='【完成】'
FIELDS={'来源','主体','性质','时间','获取'}

def pairs(value,key):
    if value=='无': return []
    rows=[]
    for item in value.split(';'):
        entity,sep,labels=item.strip().partition(' ')
        if not sep or not entity or not labels.strip():raise ValueError('invalid '+key+' pair')
        values=[v.strip() for v in labels.split(',')]
        if any(not v for v in values):raise ValueError('empty '+key+' label')
        rows.append(dict(entity=entity,roles=values) if key=='主体' else dict(observer=entity,modes=values))
    return rows

def parse(text):
    records=[];current=None;finished=False
    def close():
        if current is None:return
        if set(current['meta'])!=FIELDS or not current['body']:raise ValueError('incomplete record')
        meta=current['meta']
        records.append(dict(new_group=current['new'],sources=[v.strip() for v in meta['来源'].split(',')],part=dict(subjects=pairs(meta['主体'],'主体'),forms=[v.strip() for v in meta['性质'].split(',')],about_time=[v.strip() for v in meta['时间'].split(',')],got_by=pairs(meta['获取'],'获取'),content='\n'.join(current['body']))))
    for raw in text.splitlines():
        if not raw.strip():continue
        # Body is interpreted before control tokens, so quoted field names are safe.
        if raw.startswith('文：'):
            if current is None or finished:raise ValueError('body outside record')
            current['body'].append(raw[2:]);continue
        line=raw.strip()
        if finished:raise ValueError('trailing content after completion')
        if line in START:
            close();current=dict(new=START[line],meta={},body=[]);continue
        if line==END:
            close();current=None;finished=True;continue
        key,sep,value=line.partition('：')
        if current is None or not sep or key not in FIELDS or key in current['meta'] or current['body'] or not value.strip():raise ValueError('invalid or duplicate record field')
        current['meta'][key]=value.strip()
    if not finished:raise ValueError('missing completion marker')
    if not records:raise ValueError('empty records')
    return records

def render(records):
    def relations(rows,kind):
        return '; '.join(x['entity']+' '+','.join(x['roles']) if kind=='主体' else x['observer']+' '+','.join(x['modes']) for x in rows) or '无'
    lines=[]
    for row in records:
        p=row['part'];lines.extend(['【新段】' if row['new_group'] else '【续段】','来源：'+','.join(row['sources']),'主体：'+relations(p['subjects'],'主体'),'性质：'+','.join(p['forms']),'时间：'+','.join(p['about_time']),'获取：'+relations(p['got_by'],'获取')])
        lines.extend('文：'+v for v in p['content'].split('\n'))
    return '\n'.join(lines+[END])

def reduce_records(archive,records):
    owners={}
    for scene in archive['scenes']:
        for uid in scene['units']:owners.setdefault(uid,set()).add(scene['id'])
    output=[];seen=set();active_scene=None;group=None
    for row in records:
        sources=row['sources']
        if not sources or any(uid not in owners or len(owners[uid])!=1 for uid in sources):raise ValueError('unknown or ambiguous source')
        scope={next(iter(owners[uid])) for uid in sources}
        if len(scope)!=1:raise ValueError('record crosses scenes')
        sid=next(iter(scope))
        if sid!=active_scene:
            if sid in seen:raise ValueError('noncontiguous scene')
            if not row['new_group']:raise ValueError('scene must begin with new group')
            seen.add(sid);active_scene=sid;output.append(dict(scene=sid,episodes=[dict(segments=[])]))
        if row['new_group']:
            group=dict(sources=[],materials=[dict(parts=[])])
            output[-1]['episodes'][0]['segments'].append(group)
        if group is None:raise ValueError('missing group')
        group['sources']=list(dict.fromkeys(group['sources']+sources))
        group['materials'][0]['parts'].append(deepcopy(row['part']))
    result=accept_inline(archive,dict(scenes=output))
    # Restore exact per-record sources instead of the group's broader evidence context.
    units={u['id']:u for u in archive['units']}
    scopes=[s for sc in result['scenes'] for s in sc['scopes']]
    if len(scopes)!=len(records):raise ValueError("reducer record count mismatch")
    for item,row in zip(scopes,records):
        item['source_refs']=[dict(source=uid,start=units[uid]['start'],end=units[uid]['end'],quote=units[uid]['text']) for uid in dict.fromkeys(row['sources'])]
    result['schema']='second-pass-flat-text-v13'
    return result

def accept(archive,text):return reduce_records(archive,parse(text))

def from_inline(data):
    rows=[]
    for sc in data['scenes']:
        for ep in sc['episodes']:
            for seg in ep['segments']:
                for material in seg['materials']:
                    for i,part in enumerate(material['parts']):rows.append(dict(new_group=i==0,sources=deepcopy(seg['sources']),part=deepcopy(part)))
    return rows

SYSTEM = """你是故事外的案件分析员，完成第二轮材料整理。输入entities用于人物定位，scenes提供场景时间，passages给连续原文和来源编号。
沿正文理解重要提议、回应、行为、具体思想、决定和变化，整理为上下排列的内容记录。完整交互由一组连续记录保存。每个记录表达一份取得范围清楚的内容，获取者就在该记录旁填写；动作神态语气在取得范围一致时可和言行一起保存。私人理由、公开宣布及回应可分记录而保持同段。
开始另一段有意义的交互用【新段】，同段下一份内容用【续段】。这只是分组提示，记录编号、外层容器、关系表与原文位置均由本地建立。来源使用输入已有编号，可用英文逗号列多个。时间先后沿记录顺序保留，过去回忆标past，当前回想仍留在当前交互位置，未知时间标unknown。
每份记录依次填写：
来源：原文编号
主体：人物ID 角色; 人物ID 角色
性质：内容性质
时间：时间含义
获取：人物ID 途径; 人物ID 途径（尚未确定取得者填无）
文：本记录内容
主体角色用performer实施言行、thinker持有具体思想推论、described背景涉及者。多人用英文分号分隔，同人多角色用英文逗号；无明确主体填无。性质用speech/action/thought/narration/uncertain，可英文逗号多选。时间用current/past/future/hypothetical/unknown。
纯思想以thought和thinker明确归属，本地建立自身internal取得；模型的获取栏判断其他实际取得，如直接对话对象和在场听众。作者背景涉及人物用described，人物获知背景另依原文。第三人称也可表达人物推论，正文保留其推测性质。
获取途径用visual/auditory/bodily/reading/inferred/unspecified，多人和多途径采用主体栏相同分隔格式。每个取得者获得本条文的全部含义。叙述人物用{{人物ID}}，引语保留原称呼。正文多行时每行前写文：，各行原意与换行由本地保留。全部记录结束写【完成】。
例：a担心暴露来历，合上本子说“明天再谈”；b在旁看见动作、听见安排；c在门外只听见安排。这段来源为u1，整理为：
【新段】
来源：u1
主体：a thinker
性质：thought
时间：current
获取：无
文：{{a}}担心暴露来历。
【续段】
来源：u1
主体：a performer
性质：action
时间：current
获取：b visual
文：{{a}}合上本子。
【续段】
来源：u1
主体：a performer
性质：speech
时间：current
获取：b auditory; c auditory
文：{{a}}说：“明天再谈。”
【完成】
例中三份内容仍为同一段，a的思想自身取得本地生成，b与c取得范围不同而各自明确。正式任务按输入人物与原文展开。
"""

def build_request(previous):
    request=deepcopy(previous)
    request['messages'][0]['content']=SYSTEM
    request.pop('response_format',None)
    request['thinking']={'type':'disabled'}
    return request
