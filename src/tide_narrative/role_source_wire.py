"""Preserve model-selected role entries directly; restore source locally."""
from copy import deepcopy
import re

from .semantic_materials_r74 import EvidenceLocator, identity
from .nearby_references import NearbyReferences, scope_for
from .semantic_prompt_role_source import PROTOCOL
from .agent_log_transport import registered_subject, locate_goal, scope_receipt

FIELDS = {'选取', '作用', '方式', '指代', '称呼', '知道', '不知道', '时义', '参考', '待接'}


def parts(value):
    return [x.strip() for x in re.split('[｜|]', value)]


def names(value):
    return [] if value in {'无', '无项目'} else [x.strip() for x in re.split('[、，,；;]', value) if x.strip()]


def normalize_reference_lines(text, source_text=""):
    """Accept field headers followed by source lines; keep physical line numbers."""
    lines, receipt, reference = [], [], None
    action_continuation = False
    cognition_section = False
    system_section = False
    # Recognition of a continued quote must tolerate the same quote typography
    # as source restoration. This only recognizes a line; locator still binds it.
    quote_table = str.maketrans({'“':'"', '”':'"', '‘':"'", '’':"'"})
    comparable_source = source_text.translate(quote_table)
    known = FIELDS | {'角色', '系统补充', '正文', '内容', '归属', '取得', '联系', '称呼认知'}
    for number, raw in enumerate(text.splitlines(), 1):
        line = raw.strip()
        original = raw
        # Structural variants only: never infer a recipient or rewrite prose.
        if re.match(r'^【交互(?:[一二三四五六七八九十百\d]+)?】', line):
            line = raw = '【交互】'
            receipt.append(dict(line=number, kind='interaction_layout', original=original))
        system = re.match(r'^(?:【系统补充】|系统补充\s*[：:]?)(.*)$', line)
        if system:
            tail = re.sub(r'^主体\s*[：:]\s*', '', system[1].strip())
            line = raw = '系统补充：'+tail if tail else '【系统补充】'
            system_section = True
            reference = None
            action_continuation = cognition_section = False
            receipt.append(dict(line=number, kind='system_layout', original=original))
        if line == '【材料】':
            reference = None
            cognition_section = False
            action_continuation = True
            lines.append(line)
            continue
        if line in FIELDS or line in {'称呼组', '称呼组：', '称呼组:'}:
            line = raw = ('称呼' if line.startswith('称呼组') else line)+ '：'
            receipt.append(dict(line=number, kind='bare_field_header', original=original))
        if line == '【系统补充】':
            system_section = True
            reference = None
            action_continuation = cognition_section = False
            receipt.append(dict(line=number,kind='system_section_header',original=raw))
            lines.append('【交互】')
            continue
        if line.startswith('【交互】'):
            system_section = False
        if system_section and re.match(r'^(?:角色|主体)\s*[：:]', line):
            receipt.append(dict(line=number,kind='system_section_role',original=raw))
            raw = re.sub(r'^(?:角色|主体)\s*[：:]', '系统补充：', line)
            line = raw
        if line.startswith('【交互】') and line != '【交互】':
            receipt.append(dict(line=number,kind='interaction_heading_note',original=raw))
            lines.append('【交互】'); reference=None
            action_continuation = cognition_section = False
            continue
        # List markers are presentation only inside an explicitly opened field.
        unlisted = re.sub(r'^(?:[-*+•]\s+|\d+[.)、]\s+)', '', line)
        if unlisted != line and (reference or cognition_section):
            receipt.append(dict(line=number,kind='field_list_marker',original=raw))
            line = unlisted
            raw = line
        # Inline cognition groups expand into logical fields on the same source
        # line; accept() retains that physical line in all receipts.
        if (cognition_section or line.startswith('称呼：')) and re.search(r'(?:[；;]|——)\s*知道\s*[：:]', line):
            chunks = re.split(r'(?:[；;]|——)\s*(?=(?:知道|不知道)\s*[：:])', line)
            head = re.sub(r'^称呼\s*[：:]\s*', '', chunks[0])
            head = re.sub(r'^对象\s*[：:]\s*', '', head)
            lines.append('\n'.join(['称呼：'+head]+[c.strip().rstrip('。；;') for c in chunks[1:]]))
            receipt.append(dict(line=number, kind='inline_cognition_group', original=original))
            reference = None
            action_continuation = False
            cognition_section = True
            continue
        reference_row = re.match(r'^(选取|参考)\s*[：:](.*)$', line)
        if reference_row:
            quotes = re.split(r'(?<=[”\"])\s*[；;]\s*(?=[“\"])', reference_row[2].strip())
            if len(quotes) > 1:
                lines.append('\n'.join(reference_row[1]+'：'+q for q in quotes))
                receipt.append(dict(line=number, kind='inline_reference_list', original=original))
                reference = reference_row[1]
                action_continuation = cognition_section = False
                continue
        match = re.match(r'^([^：:]+)[：:](.*)$', line)
        if match and match[1].strip() in known:
            key, value = match[1].strip(), match[2].strip()
            reference = key if key in {'选取','参考'} else None
            action_continuation = key == '作用'
            cognition_section = key == '称呼' or (cognition_section and key in {'知道','不知道'})
            if key in {'称呼','作用'} and not value:
                receipt.append(dict(line=number,kind='multiline_field_header',field=key,original=raw))
                lines.append(''); continue
            if reference and not value:
                receipt.append(dict(line=number,kind='multiline_reference_header',original=raw))
                lines.append(''); continue
        elif not line:
            lines.append(raw); continue
        elif line.startswith(('【','```')):
            reference=None
            action_continuation = cognition_section = False
        elif cognition_section and (len(parts(line)) == 2 or
                (len(parts(line)) == 3 and parts(line)[0] == '所指对象')) and all(parts(line)):
            receipt.append(dict(line=number,kind='multiline_cognition_object',original=raw))
            lines.append('称呼：'+line); continue
        elif reference:
            # A new unrecognized field is not source text to consume silently.
            if re.match(r'^[A-Za-z_\u4e00-\u9fff]{1,12}[：:]',line) and line.translate(quote_table) not in comparable_source:
                reference=None
            else:
                receipt.append(dict(line=number,kind='multiline_reference_value',field=reference,original=raw))
                lines.append(reference+'：'+line); continue
        elif action_continuation:
            # Unknown field-looking lines remain visible for review rather than
            # being silently swallowed into personal meaning.
            if not re.match(r'^[A-Za-z_\u4e00-\u9fff]{1,12}[：:]',line):
                receipt.append(dict(line=number,kind='multiline_action_value',original=raw))
                lines.append('作用：'+line); continue
            action_continuation = False
        lines.append(raw)
    return lines, receipt


def accept(archive, text):
    if archive.get('model_protocol') != PROTOCOL:
        raise ValueError('role-source-v1 requires a matching local archive')
    local = deepcopy(archive)
    locator = EvidenceLocator(local)
    nearby = NearbyReferences(local)
    bindings = dict(local.get('model_subject_bindings', {}))
    bindings.update({e['id']: e['id'] for e in local.get('entities', [])})
    bindings.setdefault('world', 'world')
    source_id = identity('source', [(u['id'], u['text']) for u in local['units']])
    interactions, held, normalizations, restorations = [], [], [], []
    group = role = entry = cognition = None
    complete = False
    lines, reference_normalizations = normalize_reference_lines(text, "\n".join(u["text"] for u in local["units"]))
    normalizations.extend(reference_normalizations)
    pattern = re.compile(r'^(?:【(?:交互|材料)】|(?:' + '|'.join(sorted(FIELDS | {'角色', '系统补充'})) + r')\s*(?:[：:]|$))')
    last_payload = max((i for i, s in enumerate(lines, 1) if pattern.match(s.strip())), default=0)

    def new_interaction():
        g = dict(id=identity('interaction', [source_id, len(interactions)]), roles=[])
        interactions.append(g)
        return g

    def issue(number, reason, raw):
        held.append(dict(line=number, reason=reason, original=raw,
                         entry=entry['id'] if entry else None))

    for number, raw in ((n, s) for n, value in enumerate(lines, 1) for s in value.split('\n')):
        line = raw.strip()
        if not line or line.startswith('```'):
            continue
        if line.startswith('【完成】'):
            kind = 'section_completion' if number < last_payload else 'output_completion'
            complete = number >= last_payload
            normalizations.append(dict(line=number, kind=kind, original=raw))
            continue
        if line == '【交互】':
            group = new_interaction()
            role = entry = cognition = None
            continue
        if line == '【材料】':
            entry = cognition = None
            continue
        key, separator, value = line.partition('：')
        if not separator:
            key, separator, value = line.partition(':')
        key, value = key.strip(), value.strip()
        if key in {'正文', '内容', '归属', '取得', '联系', '称呼认知'} and separator:
            issue(number, 'incompatible_legacy_field', raw)
            continue
        if key in {'角色', '系统补充'} and separator and value:
            if group is None:
                group = new_interaction()
            is_system = key == '系统补充'
            role = next((r for r in group['roles'] if r['surface'] == value and r['system_only'] == is_system), None)
            if role is None:
                role = dict(id=identity('role-scope', [group['id'], key, value]), surface=value,
                            system_only=is_system, entries=[])
                group['roles'].append(role)
            entry = cognition = None
            continue
        if key not in FIELDS or not separator or not value:
            issue(number, 'unrecognized_or_empty_line', raw)
            continue
        if role is None:
            issue(number, 'missing_role_scope', raw)
            continue
        if entry is None:
            entry = dict(id=identity('role-entry', [role['id'], len(role['entries'])]),
                selections=[], actions=[], modes=[], referents=[], name_knowledge=[],
                temporal_notes=[], references=[], pending=[], status='bound')
            role['entries'].append(entry)
        if key in {'选取', '参考'}:
            found, error = locator.locate(value)
            if not found and error == 'ambiguous' and not role['system_only']:
                target = registered_subject(role['surface'], local)
                if target:
                    found = locate_goal(value, target, local, locator)
            if not found:
                issue(number, key + '_' + str(error), value)
                if key == '选取':
                    entry['status'] = 'unbound'
                    entry.setdefault('unresolved_selections', []).append(dict(anchor=value,reason=error))
                continue
            record = dict(anchor=value, source_refs=found['refs'], method=found['method'])
            entry['selections' if key == '选取' else 'references'].append(record)
            restorations.append(dict(entry=entry['id'], field=key, line=number, **deepcopy(record)))
        elif key == '作用':
            entry['actions'].append(value)
        elif key == '方式':
            entry['modes'].append(value)
        elif key == '指代':
            if value.rstrip('。.;；').strip() in {'无', '无项目'}:
                normalizations.append(dict(line=number, kind='empty_optional_referent', original=raw))
                continue
            rows = [parts(v) for v in re.split('[；;]', value)]
            if len(rows) > 1 and all(len(v) == 2 and all(v) for v in rows):
                normalizations.append(dict(line=number, kind='inline_referent_rows', original=raw))
            else:
                rows = [parts(value)]
            for values in rows:
                if len(values) == 2 and all(values):
                    entry['referents'].append(dict(expression=values[0], target_surface=values[1], line=number))
                else:
                    issue(number, 'invalid_referent_columns', value)
        elif key == '称呼':
            values = parts(value)
            cognition = None
            if len(values) == 3 and values[0] == '所指对象':
                values = values[1:]
            if len(values) == 2:
                values[0] = re.sub(r'^(?:对象|所指对象)\s*[：:]\s*', '', values[0])
                values[1] = re.sub(r'^认识时段\s*[：:]\s*', '', values[1])
            if len(values) == 2 and all(values):
                cognition = dict(target_surface=values[0], temporal_scope=values[1], known=None, unknown=None, line=number)
                if values[0] in {'所指对象', '对象'}:
                    cognition['scope_unresolved'] = True
                    cognition['raw_scope'] = value
                    issue(number, 'unfilled_cognition_target', value)
                entry['name_knowledge'].append(cognition)
            else:
                issue(number, 'invalid_cognition_scope', value)
        elif key in {'知道', '不知道'}:
            if cognition is None:
                issue(number, 'name_list_without_scope', value)
            else:
                slot = 'known' if key == '知道' else 'unknown'
                cognition[slot] = list(dict.fromkeys((cognition[slot] or []) + names(value)))
        elif key == '时义':
            entry['temporal_notes'].append(value)
        elif key == '待接':
            entry['pending'].append(value)

    def resolve(surface, refs, line):
        registered = registered_subject(surface, local)
        if registered:
            return dict(surface=surface, entities=[registered], status='registered_reference')
        if surface in bindings:
            return dict(surface=surface, entities=[bindings[surface]], status='registered_reference')
        match = nearby.resolve(surface, refs, line)
        return dict(surface=surface, **(match or dict(entities=[], status='unbound')))

    for interaction in interactions:
        for r in interaction['roles']:
            refs = [ref for e in r['entries'] for s in e['selections'] for ref in s['source_refs']]
            r['subject'] = resolve(r['surface'], refs, 0)
            for e in r['entries']:
                if local.get('source_transport') and not r['system_only']:
                    e['source_scope_receipt'] = scope_receipt(e, registered_subject(r['surface'], local), local)
                erefs = [ref for s in e['selections'] for ref in s['source_refs']]
                if not erefs:
                    e['status'] = 'unbound'
                    held.append(dict(entry=e['id'], reason='missing_selection'))
                if not e['actions']:
                    held.append(dict(entry=e['id'], reason='missing_role_meaning'))
                    if e['status'] == 'bound':
                        e['status'] = 'needs_local_review'
                e['first_stage_scope'] = scope_for(local, erefs)
                phase_ids = (e['first_stage_scope'] or {}).get('phases', [])
                e['phase_references'] = [dict(scene=s['id'], phase=p['id'],
                    placement=p.get('placement'), previous=p.get('previous'),
                    relation_to_previous=p.get('relation_to_previous'))
                    for s in local.get('scenes', []) for p in s.get('phases', []) if p['id'] in phase_ids]
                e['order_basis'] = 'model_role_sequence_with_inherited_phase_and_temporal_notes'
                for ref in e['referents']:
                    ref['scope'] = 'current_entry_actions' if local.get('output_semantics') == 'role-meaning-local-referents-v2' else 'legacy_unspecified'
                    ref['entry'] = e['id']
                    ref['target'] = resolve(ref['target_surface'], erefs, ref['line'])
                for k in e['name_knowledge']:
                    k['observer'] = r['id']
                    k['target'] = (dict(surface=k['target_surface'], entities=[], status='unfilled_target')
                        if k.get('scope_unresolved') else resolve(k['target_surface'], erefs, k['line']))
                    k['status'] = 'complete' if k['known'] is not None and k['unknown'] is not None else 'incomplete'
                    if k.get('scope_unresolved'):
                        k['status'] = 'unresolved_scope'
                    if set(k['known'] or []) & set(k['unknown'] or []):
                        k['status'] = 'conflicting'
                    k['id'] = identity('role-cognition', [e['id'], k])
                    if k['status'] != 'complete':
                        held.append(dict(entry=e['id'], reason='name_knowledge_'+k['status']))
    return dict(protocol=PROTOCOL, archive=local, interactions=interactions, completed=complete,
        legacy_completion_marker=complete, semantic_coverage_verified=False,
        parse_status='parsed_with_issues' if held else 'parsed',
        raw_output=text, held=held, receipt=dict(source=source_id, restorations=restorations,
            contextual_bindings=nearby.finish(), normalizations=normalizations, model_calls=0,
            generated_role_prose=False, reconstructed_time_edges=0))


def role_view(result, subject):
    """Direct role index; never infer membership from owners or expose system prose."""
    if result.get('protocol') != PROTOCOL:
        raise ValueError('role-source-v1 view requires role-source-v1 result')
    groups = []
    for interaction in result['interactions']:
        for role in interaction['roles']:
            if role['system_only'] or not (subject == role['id'] or subject in role['subject']['entities']):
                continue
            entries = [dict(entry=e['id'], annotation_ref=e['id'],
                source_ranges=[{k:r[k] for k in ('source', 'start', 'end')} for s in e['selections'] for r in s['source_refs']],
                first_stage_scope=deepcopy(e['first_stage_scope']), phase_references=deepcopy(e['phase_references']),
                temporal_annotation_ref=e['id'], order_basis=e['order_basis'])
                for e in role['entries'] if e['status']=='bound' and e.get('source_scope_receipt',{}).get('status')!='requires_scope_resolution']
            groups.append(dict(interaction=interaction['id'], role=role['id'], entries=entries))
    return dict(protocol=PROTOCOL, subject=subject, groups=groups,
                ready_for_direct_writer=False, consumer_contract='role_scoped_source_and_cognition', reconstructed_time_edges=0)


def role_meaning_view(result, subject):
    """Explicit content view: evidence remains local and is never concatenated."""
    if result.get('protocol') != PROTOCOL:
        raise ValueError('role-source-v1 required')
    entries=[]
    for group in result['interactions']:
        for role in group['roles']:
            if role['system_only'] or not (subject == role['id'] or subject in role['subject']['entities']):
                continue
            for entry in role['entries']:
                if entry['status']!='bound' or entry.get('source_scope_receipt',{}).get('status')=='requires_scope_resolution':
                    continue
                entries.append(dict(id=entry['id'], interaction=group['id'],
                    content='\n'.join(entry['actions']),
                    name_knowledge=deepcopy(entry['name_knowledge']),
                    temporal_notes=deepcopy(entry['temporal_notes']),
                    phase_references=deepcopy(entry['phase_references']),
                    modes=deepcopy(entry['modes']),referents=deepcopy(entry['referents']),
                    pending=deepcopy(entry['pending']),evidence_ref=entry['id']))
    return dict(schema='role-meaning-view-v1',subject=subject,entries=entries,
                evidence_policy='local_only_not_character_content',
                semantic_coverage_verified=False,ready_for_direct_writer=False)
