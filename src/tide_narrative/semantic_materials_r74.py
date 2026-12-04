"""R74 semantic content and source evidence are separate, versioned objects.

The reducer binds explicit judgments; it never infers recipients or rewrites prose.
Old annotation protocols remain available and are not reinterpreted here.
"""
from copy import deepcopy
import hashlib
import json
import re
from .quote_locator import locate_compatible, locate as locate_segments
from .nearby_references import NearbyReferences, scope_for


def identity(kind, value):
    return kind + ':' + hashlib.sha256(json.dumps(value, ensure_ascii=False, sort_keys=True).encode()).hexdigest()[:24]


def build(archive):
    from .ordered_materials import build as legacy_build
    wire, local = legacy_build(archive)
    local['model_protocol'] = 'semantic-r74'
    local['attachment_scope'] = 'semantic-nearest'
    local['personal_delivery_policy'] = 'explicit-v1'
    local['subject_declaration_policy'] = 'registry-v1'
    from .semantic_subject_packet import mount_subjects
    mount_subjects(wire, local)
    from .semantic_stage_packet import mount_stage_accounts
    mount_stage_accounts(wire, local)
    wire['处理状态']['本轮任务'] = '理解完整过程，组织有依据的语义内容及各主体作用、取得关系；依据只作证据，不整段交付。'
    return wire, local


class EvidenceLocator:
    def __init__(self, archive):
        self.units = [u for u in archive['units'] if not u.get('temporary_scope')]
        self.text = ''
        self.mapping = []
        for u in self.units:
            if self.text:
                self.text += '\n'
            start = len(self.text)
            self.text += u['text']
            self.mapping.append((start, len(self.text), u['id']))

    def locate(self, quote, anchor=None):
        start, end = anchor or (0, len(self.text))
        # An explicit list is not a head/tail envelope. Bind its members
        # independently before any abbreviated-span heuristic can swallow it.
        parts=[];last=0;stack=[];pairs={'“':'”','‘':'’','「':'」','『':'』','"':'"'}
        for i,char in enumerate(quote):
            if stack and char==stack[-1]:stack.pop()
            elif char in pairs:stack.append(pairs[char])
            elif char in '／/' and not stack:
                parts.append(quote[last:i].strip());last=i+1
        if parts and quote.strip() not in self.text[start:end]:
            parts.append(quote[last:].strip())
            if any(not p for p in parts):return None,'unlocated'
            found=[self.locate(p,anchor) for p in parts]
            if any(item is None for item,error in found):
                return None,next(error for item,error in found if item is None)
            return dict(refs=[r for item,_ in found for r in item['refs']],
                        spans=[span for item,_ in found for span in item['spans']],
                        method='explicit_disjoint_quote_list',original=quote),None
        result = locate_compatible(self.text[start:end], quote.strip())
        if result['status'] != 'located':
            # Explicit ellipsis fragments carry more information than the
            # legacy three-character fallback, including an ellipsis at the end.
            excerpt=self.text[start:end]
            kept=[(i,c) for i,c in enumerate(excerpt) if not c.isspace() and c not in '“”‘’「」『』\"\'']
            cleaned=''.join(c for _,c in kept)
            normalized=''.join(c for c in quote if not c.isspace() and c not in '“”‘’「」『』\"\'')
            strict=locate_segments(cleaned,normalized)
            if strict['status']=='located':
                first,last=strict['spans'][0][0],strict['spans'][-1][1]
                result=dict(status='located',method='all_explicit_fragments',spans=[[kept[first][0],kept[last-1][0]+1]])
        if result['status'] != 'located':
            # Prefer one genuine source span. Only then accept an explicit list
            # whose EVERY member independently binds; never guess a missing span.
            parts = [v.strip() for v in re.split('[；;]', quote) if v.strip()]
            if len(parts) > 1:
                found = [self.locate(v, anchor) for v in parts]
                if all(item is not None for item, err in found):
                    return dict(refs=[r for item, _ in found for r in item['refs']],
                                spans=[v for item, _ in found for v in item['spans']],
                                method='explicit_quote_list', original=quote), None
            return None, result['status']
        spans = [(a + start, b + start) for a, b in result['spans']]
        refs = []
        for a, b in spans:
            for x, y, uid in self.mapping:
                lo, hi = max(a, x), min(b, y)
                if lo < hi:
                    refs.append(dict(source=uid, start=lo-x, end=hi-x, quote=self.text[lo:hi]))
        return dict(refs=refs, spans=spans, method=result.get('method'), original=quote), None


def quotation_items(value):
    """Only a complete, explicit quotation list has multiple source ranges."""
    token = r'“[^“”]+”|「[^「」]+」|『[^『』]+』|"[^"\n]+"'
    matches = list(re.finditer(token, value))
    if len(matches) < 2:
        return [value]
    cursor = 0
    for match in matches:
        if value[cursor:match.start()].strip(' \t、，,；;'):
            return [value]
        cursor = match.end()
    if value[cursor:].strip(' \t、，,；;'):
        return [value]
    return [match.group() for match in matches]


def normalize_relation_lines(text):
    normalizations=[]
    # Split only an explicit new relation header, never punctuation in payload.
    lines = []
    owner_labels = {'mental','thinker','feeler','conscious','performer','described','environment'}
    modes = {'visual','auditory','reading','internal','feel','bodily','inferred','unspecified'}
    label_pattern = '|'.join(sorted(owner_labels | modes))
    for n, raw in enumerate(text.splitlines(), 1):
        match = re.match(r'^(归属|获取|对象)[：:](.*)$', raw.strip())
        if not match:
            lines.append((n,raw));continue
        key, value = match.groups()
        header = (r'\s*[^｜|；;]+[｜|]' if key == '对象' else
                  r'\s*[^\s｜|；;]+\s+(?:' + label_pattern + r')(?=[、，, /｜|\s]|$)')
        pieces=[];last=0;stack=[];pairs={'“':'”','‘':'’','「':'」','『':'』'}
        for i,char in enumerate(value):
            if stack and char==stack[-1]:stack.pop()
            elif char in pairs:stack.append(pairs[char])
            elif char in '；;' and not stack and re.match(header,value[i+1:]):
                pieces.append(value[last:i]);last=i+1
        pieces.append(value[last:])
        lines.extend((n,key+'：'+part.strip()) for part in pieces)
        if len(pieces)>1:
            normalizations.append(dict(line=n,field=key,method='explicit_relation_list',original=raw))
    return lines, normalizations


def accept(archive, text):
    if re.search(r'^\s*(角色|系统补充)[：:]', text, re.M):
        from .role_body_wire import accept_role_body
        return accept_role_body(archive, text)
    flat_acquired = re.search(r'^\s*取得[：:]', text, re.M)
    legacy_templates = re.search(r'^\s*(呈现|称签)[：:]|\{\{[^{}]+\}\}', text, re.M)
    if re.search(r'^\s*指认[：:]', text, re.M) or (flat_acquired and not legacy_templates):
        from .personal_surface_wire import accept_surface
        return accept_surface(archive, text)
    if re.search(r'^\s*(呈现|取得)[：:]|^\s*获取[：:]\s*[^｜|\n]+$',text,re.M) and re.search(r'^\s*取得[：:]',text,re.M):
        from .acquisition_context_wire import lower
        lowered, receipt=lower(text)
        result=accept(archive,lowered)
        result['raw_output']=text
        result['context_lowered_output']=lowered
        result['acquisition_context_receipt']=receipt
        result['held'].extend(dict(x,blocks_content=False) for x in receipt['issues'])
        if receipt['issues']:result['processing_status']='partial'
        return result
    if re.search(r'^\s*称签[：:]|\{\{[^{}]+\}\}',text,re.M):
        from .personal_reference_wire import expand
        expanded,receipt=expand(archive,text)
        local=deepcopy(archive)
        local['_personal_name_sources']={line:e['expanded_line'] for e in receipt['expansions'] for line in e['binding_lines']}
        result=_accept_legacy(local,expanded)
        result['raw_output']=text
        result['personal_reference_receipt']=receipt
        result['expanded_output']=expanded
        result['held'].extend(dict(x,blocks_content=False) for x in receipt['issues'])
        if receipt['issues']:result['processing_status']='partial'
        return result
    return _accept_legacy(archive,text)


def _accept_legacy(archive, text):
    archive = deepcopy(archive)
    locator = EvidenceLocator(archive)
    bindings = dict(archive.get('model_subject_bindings', {}))
    # Reserved system subject from the existing first-stage contract.
    bindings['world'] = 'world'
    for e in archive['entities']:
        bindings.setdefault(e['id'], e['id'])
    rows, held, normalizations, declarations = [], [], [], []
    current = None
    group = 0
    anchor = None
    completed = False
    owner_labels = {'mental','thinker','feeler','conscious','performer','described','environment'}
    modes = {'visual','auditory','reading','internal','feel','bodily','inferred','unspecified'}

    def issue(line, reason, raw, node=None):
        held.append(dict(line=line, reason=reason, original=raw, node=node, blocks_content=reason in {'empty_content','missing_evidence'} or reason.startswith(('依据_','原话_'))))

    def people(value):
        if value in bindings:
            return [bindings[value]]
        parts = re.split('[、，,]', value)
        if all(x.strip() in bindings for x in parts):
            return list(dict.fromkeys(bindings[x.strip()] for x in parts))
        return None

    lines, line_normalizations = normalize_relation_lines(text)
    normalizations.extend(line_normalizations)
    for n, raw in lines:
        line = raw.strip()
        if not line or line.startswith('```'):
            continue
        if completed:
            issue(n, 'after_completion', raw)
            continue
        if line == '【完成】':
            completed = True
            continue
        if line.startswith('【交互】'):
            group += 1
            current = None
            anchor = None
            continue
        if line in {'【材料】','【内容】'}:
            current = None
            if line == '【材料】':
                anchor = None
            continue
        key, sep, value = line.partition('：')
        if not sep:
            key, sep, value = line.partition(':')
        key, value = key.strip(), value.strip()
        if not sep:
            issue(n, 'unrecognized_line', raw)
            continue
        if key == '定位':
            found, err = locator.locate(value)
            anchor = (found['spans'][0][0], found['spans'][-1][1]) if found else None
            if err:
                issue(n, 'anchor_'+err, raw)
            continue
        if key == '主体':
            left, sep, quote = value.partition('｜')
            if not sep:
                left, sep, quote = value.partition('|')
            pair = left.split()
            found, err = locator.locate(quote, anchor) if sep else (None, 'syntax')
            if len(pair) != 2 or pair[1] not in {'group','individual'} or err:
                issue(n, 'subject_declaration', raw)
                continue
            declaration_key = [pair[1], found['refs']]
            if archive.get('subject_declaration_policy') == 'registry-v1':
                declaration_key.append(pair[0])
            uid = identity('entity', declaration_key)
            if pair[0] in bindings and bindings[pair[0]] != uid:
                issue(n, 'subject_conflict', raw)
                continue
            bindings[pair[0]] = uid
            declarations.append(dict(id=uid, handle=pair[0], kind=pair[1], source_refs=found['refs']))
            continue
        if key in {'内容','正文'}:
            current = dict(id='', interaction=group, content=value, evidence=[], owners=[], acquisitions=[],
                           objects=[], auxiliary=[], quotes=[], temporal_notes=[], links=[], line=n)
            rows.append(current)
            if not value:
                issue(n,'empty_content',raw,len(rows)-1)
            continue
        if current is None:
            issue(n,'outside_content',raw)
            continue
        idx = len(rows)-1
        if key in {'依据','原话','附属依据'}:
            # Quoted lists are independent utterances, not a head/tail envelope.
            # Bind every item before applying any field, preserving atomic failure.
            items = quotation_items(value) if key == '原话' else [value]
            located = []
            for item in items:
                found, err = locator.locate(item, None if key == '原话' else anchor)
                if err and key == '原话' and current['evidence']:
                    candidates=[]
                    for ref in current['evidence']:
                        base=next(x for x,y,uid in locator.mapping if uid==ref['source'])
                        match,error=locator.locate(item,(base+ref['start'],base+ref['end']))
                        if match and match['refs'] not in [c['refs'] for c in candidates]:candidates.append(match)
                    if len(candidates)==1:found,err=candidates[0],None
                if found is None:
                    found, err = locator.locate(item, anchor)
                if err and anchor is not None:
                    found, err = locator.locate(item)
                if err:
                    break
                located.append(found)
            if not err:
                found = dict(refs=[r for part in located for r in part['refs']],
                             method='explicit_quotation_list' if len(items)>1 else located[0]['method'])
            if err:
                issue(n, key+'_'+err, raw, idx)
                continue
            if key == '附属依据':
                if not current['auxiliary']:
                    issue(n,'auxiliary_without_text',raw,idx)
                else:
                    current['auxiliary'][-1]['source_refs'].extend(found['refs'])
            elif key == '原话':
                current['quotes'].extend(dict(text=''.join(r['quote'] for r in part['refs']), source_refs=part['refs']) for part in located)
            else:
                current['evidence'].extend(found['refs'])
            normalizations.append(dict(line=n, field=key, method=found['method'], original=value, refs=found['refs']))
        elif key in {'归属','获取'}:
            relation_value, scope_sep, acquired_content = value.partition('｜')
            if not scope_sep:
                relation_value, scope_sep, acquired_content = value.partition('|')
            pair = relation_value.strip().split(maxsplit=1)
            if len(pair)!=2:
                issue(n,'relation_syntax',raw,idx);continue
            entities = people(pair[0])
            labels = [x.strip() for x in re.split('[、，, /]+',pair[1]) if x.strip()]
            if key == '归属':
                normalized_labels = ['feeler' if v in {'feel','bodily'} else v for v in labels]
                if normalized_labels != labels:
                    normalizations.append(dict(line=n,field=key,method='owner_feeling_alias',original=labels,result=normalized_labels))
                labels = normalized_labels
            if key=='归属' and entities==['world'] and not set(labels)<={'described','environment'}:
                issue(n,'non_character_owner_labels',raw,idx);continue
            # Subject kind sometimes accompanies a relation; it is not an acquisition mode.
            kind_labels=[v for v in labels if v in {'group','individual'}]
            if kind_labels:
                labels=[v for v in labels if v not in {'group','individual'}]
                normalizations.append(dict(line=n,field=key,method='separate_subject_kind_from_relation',subject_kinds=kind_labels))
            allowed = owner_labels if key=='归属' else modes
            if not labels or not set(labels)<=allowed:
                issue(n,'relation_unbound_or_labels',raw,idx);continue
            if not entities:
                if key == '获取' and (not scope_sep or not acquired_content.strip()):
                    issue(n,'empty_acquired_content',raw,idx);continue
                current.setdefault('_context_relations',[]).append(dict(field=key,surface=pair[0],labels=labels,
                    content=(current['content'] if acquired_content.strip()=='同内容' else acquired_content.strip()),presentation_path='same_content' if acquired_content.strip()=='同内容' else 'direct_text',line=n,raw=raw))
                continue
            for entity in entities:
                if key=='获取' and entity not in {e['id'] for e in archive['entities']}|{d['id'] for d in declarations}:
                    issue(n,'non_character_acquisition',raw,idx);continue
                rel = dict(entity=entity, labels=labels)
                if key == '获取' and scope_sep:
                    if not acquired_content.strip():
                        issue(n,'empty_acquired_content',raw,idx);continue
                    rel['content'] = current['content'] if acquired_content.strip() == '同内容' else acquired_content.strip()
                    rel['scope_source'] = 'explicit_model_projection'
                    rel['source_line'] = n
                    rel['presentation_path'] = 'same_content' if acquired_content.strip()=='同内容' else 'direct_text'
                current['owners' if key=='归属' else 'acquisitions'].append(rel)
        elif key == '称呼':
            parts = [x.strip() for x in re.split('[｜|]',value,maxsplit=3)]
            if len(parts)!=4:
                issue(n,'name_binding_shape',raw,idx);continue
            observer,target,label,quote=parts
            observers,targets=people(observer),people(target)
            found,err=locator.locate(quote,anchor)
            if err and anchor is not None:found,err=locator.locate(quote)
            if not label or err:
                issue(n,'name_binding_unresolved',raw,idx);continue
            if not observers or not targets:
                current.setdefault('_context_names',[]).append(dict(observer=observer,target=target,label=label,
                    evidence=found['refs'],line=n,raw=raw))
                continue
            if len(observers)!=1:
                issue(n,'name_binding_unresolved',raw,idx);continue
            record=dict(observer=observers[0],entity=targets[0] if len(targets)==1 else identity('entity-set',sorted(targets)),
                label=label,evidence=found['refs'],authority='second_stage_semantic_proposal',kind='reference_not_name_acquisition')
            if n in archive.get('_personal_name_sources',{}):record['acquisition_line']=archive['_personal_name_sources'][n]
            if len(targets)>1:record['entities']=sorted(targets)
            current.setdefault('name_bindings',[]).append(record)
        elif key == '对象':
            role, sep, who = value.partition('｜')
            if not sep:role,sep,who=value.partition('|')
            entities = people(who.strip())
            if not sep or not role.strip() or not who.strip():
                issue(n,'object_syntax',raw,idx);continue
            # Resolve enumerated members separately; an unbound object does
            # not erase a known participant beside it. No guessed group members.
            surfaces=[who.strip()] if entities else [v.strip() for v in re.split('[、，,]',who) if v.strip()]
            for surface in surfaces:
                targets=people(surface)
                if targets:
                    current['objects'].extend(dict(entity=e,role=role.strip(),surface=surface,binding_status='bound') for e in targets)
                else:
                    current['objects'].append(dict(entity=None,surface=surface,role=role.strip(),binding_status='unresolved',source_line=n))
                    issue(n,'object_unbound',key+'：'+role+'｜'+surface,idx)
        elif key == '附属':
            current['auxiliary'].append(dict(content=value,source_refs=[],use='system_auxiliary_not_acquired_fact'))
        elif key in {'时义','时间'}:
            current['temporal_notes'].append(value)
        elif key == '联系':
            relation, sep, quote = value.partition('｜')
            if not sep:relation,sep,quote=value.partition('|')
            found,err=locator.locate(quote) if sep else (None,'syntax')
            prefix_entities=[]
            method='source_reference'
            if err and sep:
                # Explicit dialogue inside a descriptive locator is a lexical
                # anchor, not a request for local semantic paraphrasing.
                quoted=re.findall(r'“[^”]+”|「[^」]+」|"[^"]+"',quote)
                if len(quoted)==1:
                    attempt,problem=locator.locate(quoted[0])
                    if attempt:
                        prefix=quote.split(quoted[0],1)[0]
                        prefix_entities=list({eid for name,eid in bindings.items() if name and name in prefix})
                        found,err=attempt,None;method='explicit_dialogue_anchor'
            current['links'].append(dict(relation=relation.strip(),target_evidence=found['refs'] if found else [],
                target_locator=quote,locator_status=err or 'located',binding_method=method,prefix_entities=prefix_entities))
            if err:issue(n,'link_'+err,raw,idx)
        elif key == '额外取得' and value=='未建立':
            current['extra_acquisition']='no_evidence_declared'
        else:
            issue(n,'unknown_field',raw,idx)
    references=NearbyReferences(archive)
    for i,row in enumerate(rows):
        for pending in row.pop('_context_relations',[]):
            resolved=references.resolve(pending['surface'],row['evidence'],pending['line'])
            if not resolved:
                issue(pending['line'],'relation_unbound_or_labels',pending['raw'],i);continue
            for entity in resolved['entities']:
                relation=dict(entity=entity,labels=pending['labels'],context_reference=resolved['reference'],
                              binding_status=resolved['status'])
                if pending['field']=='获取':
                    relation.update(content=pending['content'],scope_source='explicit_model_projection',source_line=pending['line'],presentation_path=pending['presentation_path'])
                row['owners' if pending['field']=='归属' else 'acquisitions'].append(relation)
    # Naming rows use the same scoped subject namespace as owner/acquisition
    # rows. Resolve only after those existing relations have been assembled.
    for i,row in enumerate(rows):
        for pending in row.pop('_context_names',[]):
            observer=people(pending['observer'])
            if not observer:
                resolved=references.resolve(pending['observer'],row['evidence'],pending['line'])
                observer=resolved['entities'] if resolved else []
            targets=people(pending['target'])
            if not targets:
                resolved=references.resolve(pending['target'],pending['evidence'],pending['line'])
                targets=resolved['entities'] if resolved else []
            if len(observer)!=1 or not targets:
                issue(pending['line'],'name_binding_unresolved',pending['raw'],i);continue
            record=dict(observer=observer[0],entity=targets[0] if len(targets)==1 else identity('entity-set',sorted(targets)),
                label=pending['label'],evidence=pending['evidence'],authority='second_stage_semantic_proposal',kind='reference_not_name_acquisition')
            if pending['line'] in archive.get('_personal_name_sources',{}):record['acquisition_line']=archive['_personal_name_sources'][pending['line']]
            if len(targets)>1:record['entities']=sorted(targets)
            row.setdefault('name_bindings',[]).append(record)
    for row in rows:
        for obj in row['objects']:
            if obj['entity'] is None:
                scope=scope_for(archive,row['evidence'])
                # Reuse a registered subject reference, never classify an arbitrary object as a person.
                if not any(r['surface']==obj['surface'] and r['scope']==scope for r in references.records.values()):
                    continue
                resolved=references.resolve(obj['surface'],row['evidence'],obj.get('source_line',row['line']))
                if resolved:
                    obj.update(entity=resolved['entities'][0] if len(resolved['entities'])==1 else identity('entity-set',sorted(resolved['entities'])),context_reference=resolved['reference'],
                               binding_status=resolved['status'],members=resolved['entities'])
                    held[:]=[h for h in held if not (h['reason']=='object_unbound' and h['line']==obj.get('source_line') and h['original'].endswith('｜'+obj['surface']))]
    explicit_lines=set(archive.get('_personal_name_sources',{}).values())
    for row in rows:
        for rel in row['acquisitions']:
            if rel.get('source_line') in explicit_lines:rel['presentation_path']='explicit_reference'
    binding_receipts=references.finish()
    deliveries=[]
    for i,row in enumerate(rows):
        row['evidence']=list({json.dumps(x,sort_keys=True):x for x in row['evidence']}.values())
        row['id']=identity('semantic', [row['interaction'],row['content'],row['evidence'],row['owners'],row['objects'],row['temporal_notes']])
        if not row['evidence']:
            issue(row['line'],'missing_evidence',row['content'],i)
        row['time_context']=[dict(scene=s['id'],phase=p['id'],placement=p['placement'],previous=p.get('previous'),relation_to_previous=p['relation_to_previous'])
                             for s in archive.get('scenes',[]) for p in s['phases'] if any(r['source'] in p['units'] for r in row['evidence'])]
        row['time_context_semantics']='source_stage_association_not_all_events_simultaneous'
        row['pending_fields']=[x for x in held if x.get('node')==i and not x['blocks_content']]
        row['status']='held' if any(x.get('node')==i and x['blocks_content'] for x in held) else 'candidate'
        if row['status']=='held':continue
        grants={}
        for rel in row['acquisitions']:
            if archive.get('personal_delivery_policy') in ('explicit-v1', 'role-body-v1') and rel.get('scope_source') != 'explicit_model_projection':
                issue(row['line'],'personal_scope_unselected',rel['entity'],i)
                continue
            grants.setdefault((rel['entity'],rel.get('content',row['content'])),set()).update(rel['labels'])
        explicit_people={rel['entity'] for rel in row['acquisitions'] if rel.get('scope_source')=='explicit_model_projection' and rel.get('content')}
        for rel in row['owners']:
            if rel['entity'] not in explicit_people and set(rel['labels']) & {'mental','thinker','feeler','conscious'}:
                if archive.get('personal_delivery_policy') == 'role-body-v1':
                    continue
                if archive.get('personal_delivery_policy') == 'explicit-v1':
                    issue(row['line'],'personal_delivery_unselected',rel['entity'],i)
                else:
                    grants.setdefault((rel['entity'],row['content']),set()).add('internal')
        row['pending_fields']=[x for x in held if x.get('node')==i and not x['blocks_content']]
        for (entity,content),via in grants.items():
            deliveries.append(dict(id=identity('delivery',[row['id'],entity,content]),entity=entity,content_ref=row['id'],
                interaction=row['interaction'],content=content,modes=sorted(via),quotes=deepcopy(row['quotes']) if content==row['content'] else [],
                temporal_notes=[],time_context=deepcopy(row['time_context']),authority='candidate_not_confirmed_knowledge'))
    for delivery in deliveries:
        node=next(r for r in rows if r['id']==delivery['content_ref'])
        delivery['presentation_paths']=sorted({rel.get('presentation_path','legacy_implicit') for rel in node['acquisitions'] if rel['entity']==delivery['entity'] and rel.get('content',node['content'])==delivery['content']})
        names=[deepcopy(b) for b in node.get('name_bindings',[]) if b['observer']==delivery['entity']]
        names=[b for b in names if 'acquisition_line' not in b or any(
            rel['entity']==delivery['entity'] and rel.get('content',node['content'])==delivery['content']
            and rel.get('source_line')==b['acquisition_line'] for rel in node['acquisitions'])]
        if names:delivery['name_bindings']=names
    coverage=[]
    for row in rows:
        selected={a['entity'] for a in row['acquisitions']}
        for obj in row['objects']:
            members=obj.get('members') or ([obj['entity']] if obj['entity'] else [])
            coverage.append(dict(content_ref=row['id'],object_surface=obj['surface'],role=obj['role'],
                entities=members,state='selected' if members and set(members)<=selected else 'unassessed',
                meaning='tracking_only_not_evidence_of_acquisition_or_ignorance'))
    archive.pop('_personal_name_sources',None)
    edges=[]
    for row in rows:
        for link in row['links']:
            def covers(other):
                return bool(link['target_evidence']) and all(
                    any(a['source']==b['source'] and a['start']<=b['start'] and a['end']>=b['end']
                        for a in other['evidence']) for b in link['target_evidence'])
            matches=[other['id'] for other in rows if other['id']!=row['id'] and covers(other)
                     and (not link.get('prefix_entities') or set(link['prefix_entities']) <= {r['entity'] for r in other['owners']})]
            edges.append(dict(source=row['id'],relation=link['relation'],target_candidates=matches,evidence=link['target_evidence'],target_locator=link.get('target_locator'),binding_method=link.get('binding_method'),
                              status='candidate' if len(matches)==1 else 'unresolved',direction='source_relation_to_target'))
    if archive.get('subject_declaration_policy') == 'registry-v1':
        known={e['id'] for e in archive['entities']}
        for declaration in declarations:
            if declaration['id'] not in known:
                archive['entities'].append(dict(id=declaration['id'],names=[declaration['handle']],kind=declaration['kind'],
                    source_refs=deepcopy(declaration['source_refs']),status='second_stage_candidate',origin='explicit_subject_declaration'))
                known.add(declaration['id'])
            archive.setdefault('model_subject_bindings',{})[declaration['handle']]=declaration['id']
    return dict(schema='semantic-materials-r74',archive=archive,nodes=rows,deliveries=deliveries,relations=edges,
                acquisition_coverage=coverage,acquisition_coverage_status='unassessed' if any(x['state']=='unassessed' for x in coverage) else 'recorded_for_explicit_objects_only',declarations=declarations,context_binding_receipts=binding_receipts,held=held,normalizations=normalizations,completed=completed,
                processing_status='complete_candidate' if completed and not held else 'partial',authority='model_proposal',raw_output=text)


def character_view(result, entity):
    """Content-only candidate view; never include wider system evidence or aliases."""
    return [deepcopy(d) for d in result['deliveries'] if d['entity']==entity]
