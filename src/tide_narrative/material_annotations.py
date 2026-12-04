"""Main-contract R35 relation annotations over immutable source materials."""
import copy,hashlib,re
from .quote_locator import locate, locate_head_tail, locate_compatible
from .second_pass_annotations import ROLES as LEGACY_ROLES, MODES
ROLES=set(LEGACY_ROLES)|{'mental'}
from .second_pass_visibility_v34 import delivery_time

SYSTEM = """你是故事外的案件分析员，执行第二轮材料标注。输入是整章场景/时间整理及对应原文：context、phases、time_notes是第一轮整理支架，passages仍是完整原文，不是已经逐句判好的角色记忆。entities是系统实体索引，包含别名不代表人物都知道这些名字。

第一轮的context、phases、time_notes及background已经整理系统场景、时间和背景，直接沿用来理解原文；本轮返回人物归属与取得范围。背景和环境说明是系统参考，获取行仍选passages中该人物实际取得的原文范围。

核心任务是按原文与上下文判断：这些内容属于谁的行为、话语、具体思想、感受或背景；各角色实际取得哪部分。可见性与信息差决定必要边界。重要提议、回应、条件、决定和变化保留联系，同范围的动作语气可合写。好结果不是拆得多，而是每人得到的信息准确且完整交互可读。

先读完整场景和既有时间，再标明确的重要内容与获取；附带表现按相同范围就近保留，含糊感受用feeler/feel粗记。没有具体思想的思索过程可随表达，有具体未说思想则保留其归属。旁白可能承载人物推论，也可能介绍背景，由语境判断；第三人称不等于全员已知。听见某人说过仍是其说法，不自动成为事实或信念。原话中“我”指发话者，原称呼保持。对谁说、谈到谁和实际听众可不同。

本地保留全文、时间、编号与来源，你只返回关系和它作用的原文范围。一个【交互】内可有多个【材料】，每个材料写来源代号，下面继续写任意条关系。无需另写正文、内容性质、外层范围、字符偏移或关系编号。
归属：人物ID 角色｜原文范围
角色用performer实施、thinker具体思想/推论持有者、feeler感受持有者、conscious明确有意识自身内容、described被介绍者；同范围多角色可逗号连接。环境用输入environment_subject加environment。每条归属只管自己的范围。thinker/feeler/conscious的自身内容本地复用，无需再填一次自己获取；performer/described本身不表示本人知道全部过程。
获取：人物ID 方式｜原文范围
方式visual看见、auditory听见、internal自身明确意识、reading读到、inferred角色依据线索推断、feel/bodily感受、unspecified已取得但途径未明，可多选。每个角色只收到该行范围；方式不是过滤整段的指令。可多行取得、同源多范围，不按人数重写一遍事件。

范围是来源中的原样片段，可写全段以明确选择全文；多个不连续片段用省略号连接，本地唯一定位并保存分段，中间未选文字不交付。解释写在原文里的归属由你判断，引用行直接选择实际文字。本地不补缺失关系。确认没有额外取得可写“额外取得：未建立”；省略此行只表示未声明，不影响已明确内容保存，也不等于人物不知道。
时间沿第一轮支架，来源顺序只辅助阅读。现在回忆过去、说未来计划仍保持各自时义；相邻不自动因果。环境作为状态/变化对象，人物作为取得者。系统材料可保留背景；角色可见范围仍按场景与原文判断。

完整示例，a林岚、b陈越，u1：“林岚担心账本暴露自己，趁陈越背对着她，把账本藏进抽屉。”u2：“陈越转身后，林岚笑着说：‘账本已经烧了。’陈越听后松了口气，回答：‘那我就放心了。’”
【交互】
【材料】
来源：u1
归属：a thinker｜林岚担心账本暴露自己
归属：a conscious,performer｜趁陈越背对着她，把账本藏进抽屉。
额外取得：未建立
【材料】
来源：u2
归属：a conscious,performer｜林岚笑着说：‘账本已经烧了。’
获取：b visual,auditory｜林岚笑着说：‘账本已经烧了。’
归属：b conscious,performer｜陈越听后松了口气，回答：‘那我就放心了。’
获取：a visual,auditory｜陈越听后松了口气，回答：‘那我就放心了。’
【完成】
私人理由、实际藏匿和公开说法相连，陈越只得到说法及表现，林岚还保有自身思想和实际藏匿。笑与话可合写；把藏匿和私想交给陈越会改变信息差；概括成“她骗了他”则会丢失过程。若丙隔墙只能听到，两次话语单独给丙auditory，不把可见动作一起给他。这是同一交互不同感官取得范围的区别。
同段“她出生于海边，此时抬手招呼同伴”，前半可以归属described，后半另归属conscious,performer；同伴只取得原文支持的招呼，自身归属也只作用所选部分。背景不会因为人物实施了后半动作而自动归入其取得。
正式任务覆盖所有输入场景至最后一段，按完整交互组织，最后一次【完成】。示例只说明判断与返回格式。
"""

def accept(archive,text):
    archive=copy.deepcopy(archive)
    anchor_audit=[];anchor_issues=[]
    if archive.get('model_protocol')=='ordered-text-r42':
        from .ordered_materials import reduce_output
        text,anchor_audit,anchor_issues=reduce_output(archive,text)
    locator=locate_compatible if archive.get('quote_encoding')=='head-tail-v1' else locate
    archive=copy.deepcopy(archive)
    declarations=[];handles={}
    units={u['id']:u for u in archive['units']};entities={e['id'] for e in archive['entities']}
    envs=set();times={}
    for s in archive.get('annotation_packet',{}).get('scenes',[]):
        envs.add(s['environment_subject'])
        local_scene=next((x for x in archive.get('scenes',[]) if x['id']==s['id']),s)
        for p in s['passages']:
            times[p['id']]=delivery_time({'scene':s['id'],'phases':[x for x in local_scene['phases'] if p['id'] in x.get('units',[])]})
    nodes=[];active_core=None
    rows=[];held=list(anchor_issues);blocks=[];normalizations=list(anchor_audit);block=None;group=0;completed=False
    def issue(line,reason):held.append({'line':line,'source':block.get('source') if block else None,'reason':reason})
    for n,raw in enumerate(text.splitlines(),1):
        line=raw.strip()
        if not line:continue
        if completed:issue(n,'after_completion');continue
        if line=='【交互】':group+=1;block=None;active_core=None;continue
        if line=='【材料】':
            active_core=None
            block={'interaction':group,'source':None,'extra_acquisition':'not_declared'};blocks.append(block);continue
        if line=='【完成】':completed=True;continue
        if block is None:issue(n,'outside_material');continue
        key,sep,value=line.partition('：')
        if not sep:
            key,sep,value=line.partition(':')
            if sep:normalizations.append({'line':n,'kind':'field_separator','original':raw,'normalized':key+'：'+value})
        key=key.strip()
        if key=='来源' and sep:
            if block['source'] is not None:issue(n,'duplicate_source')
            else:block['source']=value.strip()
            continue
        if key=='额外取得' and value=='未建立':block['extra_acquisition']='no_evidence_declared';continue
        if key=='主体' and sep:
            source=block['source']
            left,bar,quote=value.partition('｜')
            if not bar:left,bar,quote=value.partition('|')
            pair=left.strip().split()
            if source not in units or not bar or len(pair)!=2 or pair[1] not in {'individual','group'}:
                issue(n,'entity_declaration_syntax');continue
            handle,kind=pair;quote=quote.strip()
            located=locator(units[source]['text'],quote)
            if located['status']!='located':issue(n,'entity_declaration_quote');continue
            if handle in entities or handle in envs or handle in handles:
                issue(n,'entity_declaration_conflict');continue
            identity='entity:'+hashlib.sha256(repr((source,kind,located['spans'])).encode()).hexdigest()[:20]
            refs=[{'source':source,'start':a,'end':b,'quote':units[source]['text'][a:b]} for a,b in located['spans']]
            record={'id':identity,'names':[quote],'kind':kind,'source_refs':refs}
            if identity not in entities:archive['entities'].append(record);entities.add(identity)
            handles[handle]=identity
            declarations.append({'line':n,'handle':handle,'entity':identity,'source':source,'kind':kind,'source_refs':refs})
            continue
        if key in {'核心','附属'} and sep:
            source=block['source']
            if key=='核心':active_core=None
            if source not in units:issue(n,'unknown_source');continue
            located=locator(units[source]['text'],value.strip())
            if located['status']!='located':issue(n,'content_'+located['status']);continue
            if located.get('method')=='quote_format_normalized':normalizations.append({'line':n,'kind':'quote_format_normalized','source':source,'original':value.strip(),'spans':located['spans']})
            if key=='附属' and active_core is None:issue(n,'attachment_without_core');continue
            parent=active_core if key=='附属' else None
            if parent and archive.get('attachment_scope')=='sentence-r52':
                core=next(x for x in nodes if x['id']==parent)
                start=min(core['parts'][0]['start'],located['spans'][0][0])
                end=max(core['parts'][-1]['end'],located['spans'][-1][1])
                envelope=units[source]['text'][start:end].rstrip('。！？!?\"”’」』 \t\r\n')
                if re.search(r'[。！？!?]',envelope):
                    issue(n,'attachment_cross_sentence');continue
            identity='content:'+hashlib.sha256(repr((source,group,key,parent,located['spans'])).encode()).hexdigest()[:20]
            nodes.append({'id':identity,'source':source,'interaction':group,'kind':key,'parent':parent,'parts':[{'start':a,'end':b,'text':units[source]['text'][a:b]} for a,b in located['spans']]})
            if key=='核心':active_core=identity
            continue
        if key not in ('归属','获取') or not sep:issue(n,'unknown_field');continue
        source=block['source']
        if source not in units:issue(n,'unknown_source');continue
        left,sep,quote=value.partition('｜')
        if not sep:left,sep,quote=value.partition('|')
        pair=re.split(r'[\s,，]+',left.strip(),maxsplit=1)
        if not sep or len(pair)!=2:issue(n,'relation_syntax');continue
        entity,tags=pair
        entity=handles.get(entity,entity)
        if re.match(r'^'+re.escape(entity)+r'[,，]',left.strip()):
            normalizations.append({'line':n,'kind':'entity_label_separator','original':left.strip(),'normalized':entity+' '+tags})
        labels=[v.strip() for v in re.split(r'[,，、;；/\s]+',tags.strip()) if v.strip()]
        original_labels=list(labels)
        aliases={'thinke':'thinker'}
        labels=[aliases.get(v.lower(),v.lower()) for v in labels]
        if labels!=original_labels:
            normalizations.append({'line':n,'kind':'label_spelling','original':raw,'labels':labels})
        original_key=key
        if labels and set(labels)<=MODES and not set(labels)&ROLES:key='获取'
        elif labels and set(labels)<=ROLES and not set(labels)&MODES:key='归属'
        if key!=original_key or tags!=','.join(labels):
            normalizations.append({'line':n,'kind':'relation_format','original':raw,'normalized':key+'：'+entity+' '+','.join(labels)+'｜'+quote.strip()})
        allowed=ROLES if key=='归属' else MODES
        invalid=[v for v in labels if v not in allowed]
        valid=[v for v in labels if v in allowed]
        if key=='获取' and valid and invalid:
            held.append({'line':n,'source':source,'reason':'unsupported_labels','labels':invalid,'original':raw,'retained_labels':valid})
            normalizations.append({'line':n,'kind':'partial_label_acceptance','original':raw,'labels':valid})
            labels=valid
        if not labels or not set(labels)<=allowed:issue(n,'invalid_labels');continue
        if entity not in entities and not (key=='归属' and entity in envs and set(labels)<={'environment','described'}):issue(n,'unknown_entity');continue
        original=units[source]['text'];quote=quote.strip()
        core_ref=None
        if quote=='本核心' and archive.get('core_reference_protocol')=='r53':
            if active_core is None:issue(n,'relation_without_core');continue
            core=next(x for x in nodes if x['id']==active_core)
            core_ref=active_core
            located={'status':'located','method':'core_reference','spans':[(p['start'],p['end']) for p in core['parts']]}
        else:
            located=locator(original,original if quote=='全段' else quote)
        if located['status']!='located':issue(n,'quote_'+located['status']);continue
        if located.get('method')=='quote_format_normalized':normalizations.append({'line':n,'kind':'quote_format_normalized','source':source,'original':quote,'spans':located['spans']})
        parts=[{'start':a,'end':b,'text':original[a:b]} for a,b in located['spans']]
        identity=hashlib.sha256(repr((source,key,entity,tuple(sorted(labels)),located['spans'])).encode()).hexdigest()[:20]
        rows.append({'id':'relation:'+identity,'source':source,'relation':key,'entity':entity,'labels':labels,'quote':quote,'locator_method':located['method'],'parts':parts,'interaction':group,'time_context':times.get(source,{})})
        if core_ref:rows[-1]['core_ref']=core_ref
    from .continuous_sources import project_records
    nodes,rows,blocks,continuous_scopes=project_records(nodes,rows,blocks,units,times)
    if continuous_scopes:
        archive['continuous_source_scopes']=copy.deepcopy(continuous_scopes)
        archive['units']=[u for u in archive['units'] if not u.get('temporary_scope')]
        units={u['id']:u for u in archive['units']}
        for declaration in declarations:
            expanded=[]
            for ref in declaration['source_refs']:
                if ref['source'] not in continuous_scopes:expanded.append(ref);continue
                for m in continuous_scopes[ref['source']]['mapping']:
                    a=max(ref['start'],m['start']);b=min(ref['end'],m['end'])
                    if a<b:expanded.append({'source':m['source'],'start':a-m['start'],'end':b-m['start'],'quote':units[m['source']]['text'][a-m['start']:b-m['start']]})
            declaration['source_refs']=expanded
        for entity in archive['entities']:
            matched=next((d for d in declarations if d['entity']==entity['id']),None)
            if matched:entity['source_refs']=copy.deepcopy(matched['source_refs'])
    # Deterministic projection from already explicit role/range; no semantic filling.
    deliveries={}
    for r in rows:
        modes=r['labels'] if r['relation']=='获取' else (['internal'] if set(r['labels']) & {'thinker','feeler','conscious','mental'} else [])
        if not modes:continue
        key=hashlib.sha256(repr((r['source'],r['entity'],[(p['start'],p['end']) for p in r['parts']])).encode()).hexdigest()[:20]
        if key not in deliveries:
            deliveries[key]={'id':'delivery:'+key,'source':r['source'],'entity':r['entity'],'parts':copy.deepcopy(r['parts']),'modes':[],'basis':[],'interaction':r['interaction'],'time_context':copy.deepcopy(r['time_context'])}
        d=deliveries[key];d['modes']=sorted(set(d['modes'])|set(modes));d['basis'].append(r['id'])
    for b in blocks:
        if b['source'] not in units:held.append({'source':b['source'],'reason':'invalid_material_source'})
        if b['extra_acquisition']=='no_evidence_declared' and any(r['source']==b['source'] and r['interaction']==b['interaction'] and r['relation']=='获取' for r in rows):held.append({'source':b['source'],'reason':'conflicting_extra_decision'})
    order={u['id']:i for i,u in enumerate(archive['units'])}
    ds=sorted(deliveries.values(),key=lambda d:(order[d['source']],d['parts'][0]['start']))
    if archive.get('core_reference_protocol')=='r53':
        by_id={r['id']:r for r in rows}
        for d in ds:
            range_groups=sorted({by_id[r]['range_group'] for r in d['basis'] if 'range_group' in by_id[r]})
            if range_groups:d['range_groups']=range_groups
            core_ids={by_id[r].get('core_ref') for r in d['basis']} - {None}
            d['auxiliary_context']=[dict(copy.deepcopy(x),use='auxiliary_not_acquired_fact') for x in nodes if x['kind']=='附属' and x['parent'] in core_ids]

    return {'schema':'material-annotations-r35','content_nodes':nodes,'processing_status':('incomplete' if not completed else ('partial' if held else 'complete')),'has_usable_relations':bool(rows),'normalizations':normalizations,'entity_declarations':declarations,'system_archive':copy.deepcopy(archive),'relations':rows,'deliveries':ds,'blocks':blocks,'held':held,'completed':completed,'structurally_complete':completed and not held,'unannotated_sources':[u for u in units if u not in {r['source'] for r in rows}]}

def project_interactions(result,entity):
    return [copy.deepcopy(d) for d in result['deliveries'] if d['entity']==entity]
