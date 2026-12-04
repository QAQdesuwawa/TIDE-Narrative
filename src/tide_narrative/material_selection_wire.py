"""Local receiver for semantic selections; source restoration is system-only.

No model calls, recipient inference, prose rewriting, or time linearization.
"""
from copy import deepcopy
import re

from .nearby_references import NearbyReferences, scope_for
from .semantic_materials_r74 import EvidenceLocator, identity
from .semantic_prompt_material_selection import PROTOCOL

FIELDS = {'选取', '归属', '取得', '指代', '时义', '待接', '联系', '参考',
          '称呼认知', '知道', '不知道'}
LEGACY = {'正文', '角色', '系统补充', '内容', '获取', '依据', '原话'}


def _parts(value):
    return [v.strip() for v in re.split('[｜|]', value)]


def _names(value):
    if value.strip() in {'无', '无项目', '无明确项目'}:
        return []
    return [v.strip() for v in re.split('[、，,；;]', value) if v.strip()]


def accept(archive, text):
    """Accept only the explicit new protocol; retain every unbound item in receipt."""
    if archive.get('model_protocol') != PROTOCOL:
        raise ValueError('source-selection-v1 requires its own build/local archive')
    local = deepcopy(archive)
    rows, held, normalizations = [], [], []
    current = None
    group = 0
    completed = False
    lines = text.splitlines()
    payload_pattern = re.compile(r'^(?:【(?:交互|材料)】|(?:' + '|'.join(sorted(FIELDS | LEGACY)) + r')\s*(?:[：:]|$))')
    last_payload = max((n for n, raw in enumerate(lines, 1)
                        if payload_pattern.match(raw.strip())), default=0)
    for number, raw in enumerate(lines, 1):
        line = raw.strip()
        if not line or line.startswith('```'):
            continue
        if completed:
            held.append(dict(line=number, reason='after_completion', original=raw))
            continue
        if line.startswith('【完成】'):
            # A section footer is not the end of a later material. Its optional
            # explanation is transport commentary, never acquired source text.
            if number < last_payload:
                normalizations.append(dict(line=number, kind='section_completion', original=raw))
            else:
                completed = True
                if line != '【完成】':
                    normalizations.append(dict(line=number, kind='annotated_completion', original=raw))
            continue
        if line == '【交互】':
            group += 1
            current = None
            continue
        if line == '【材料】':
            current = None
            continue
        key, separator, value = line.partition('：')
        if not separator:
            key, separator, value = line.partition(':')
        key, value = key.strip(), value.strip()
        if key in LEGACY and separator:
            raise ValueError('legacy generated-body response requires legacy receiver: ' + key)
        if not separator or key not in FIELDS or not value:
            held.append(dict(line=number, reason='unrecognized_or_empty_line', original=raw))
            if current is not None:
                current['parse_issues'].append(number)
            continue
        if current is None:
            current = dict(group=group, line=number, fields=[], parse_issues=[])
            rows.append(current)
        current['fields'].append((key, value, number))

    locator = EvidenceLocator(local)
    nearby = NearbyReferences(local)
    bindings = dict(local.get('model_subject_bindings', {}))
    bindings.setdefault('world', 'world')
    bindings.update({e['id']: e['id'] for e in local.get('entities', [])})
    source_key = identity('source', [(u['id'], u['text']) for u in local['units']])
    materials, receipts, knowledge = [], [], []

    for index, row in enumerate(rows):
        mid = identity('selection', [source_key, row['group'], index])
        node = dict(id=mid, interaction=identity('interaction', [source_key, row['group']]),
                    selections=[], owners=[], acquisitions=[], referents=[],
                    temporal_notes=[], pending=[], links=[], references=[],
                    name_knowledge=[], status='bound', source_scope='system_evidence')
        if row['parse_issues']:
            node['status'] = 'needs_local_review'

        def problem(line, reason, original):
            held.append(dict(line=line, reason=reason, original=original, material=mid))

        for key, value, number in row['fields']:
            if key not in {'选取', '参考'}:
                continue
            found, error = locator.locate(value)
            if not found:
                problem(number, key + '_' + str(error), value)
                if key == '选取':
                    node['status'] = 'unbound'
                continue
            bound = dict(quote=value, source_refs=found['refs'], method=found['method'])
            node['selections' if key == '选取' else 'references'].append(bound)
            receipts.append(dict(material=mid, field=key, line=number, **deepcopy(bound)))
        refs = [r for selection in node['selections'] for r in selection['source_refs']]
        if not refs:
            node['status'] = 'unbound'
            problem(row['line'], 'missing_selection', '')
        node['first_stage_scope'] = scope_for(local, refs)

        def subject(surface, number):
            if surface in bindings:
                return dict(surface=surface, entities=[bindings[surface]], status='registered_reference')
            resolved = nearby.resolve(surface, refs, number)
            return dict(surface=surface, **(resolved or dict(entities=[], status='unbound')))

        active_knowledge = None
        for key, value, number in row['fields']:
            if key in {'选取', '参考'}:
                continue
            parts = _parts(value)
            if key in {'归属', '取得', '指代', '联系'}:
                if len(parts) != 2 or not all(parts):
                    problem(number, 'invalid_relation_columns', key + '：' + value)
                    node['status'] = 'needs_local_review' if node['status'] == 'bound' else node['status']
                    continue
                left, right = parts
                if key in {'归属', '取得'}:
                    people = [left] if left in bindings else _names(left)
                    destination = node['owners' if key == '归属' else 'acquisitions']
                    for person in people:
                        relation = dict(subject=subject(person, number), meaning=right)
                        if relation not in destination:
                            destination.append(relation)
                elif key == '指代':
                    node['referents'].append(dict(expression=left, target=subject(right, number)))
                else:
                    target, error = locator.locate(right)
                    node['links'].append(dict(kind=left, target_quote=right,
                        target_refs=target['refs'] if target else [], status='bound' if target else 'unbound'))
                    if not target:
                        problem(number, 'link_' + str(error), value)
            elif key == '时义':
                node['temporal_notes'].append(value)
            elif key == '待接':
                node['pending'].append(value)
            elif key == '称呼认知':
                active_knowledge = None
                if len(parts) != 3 or not all(parts):
                    problem(number, 'invalid_name_scope', value)
                    continue
                active_knowledge = dict(observer=subject(parts[0], number),
                    target=subject(parts[1], number), temporal_scope=parts[2],
                    material=mid, known=None, unknown=None)
                node['name_knowledge'].append(active_knowledge)
                knowledge.append(active_knowledge)
            elif key in {'知道', '不知道'}:
                if active_knowledge is None:
                    problem(number, 'name_list_without_scope', value)
                else:
                    slot = 'known' if key == '知道' else 'unknown'
                    active_knowledge[slot] = list(dict.fromkeys((active_knowledge[slot] or []) + _names(value)))
        materials.append(node)

    for record in knowledge:
        record['status'] = 'complete' if record['known'] is not None and record['unknown'] is not None else 'incomplete'
        if set(record['known'] or []) & set(record['unknown'] or []):
            record['status'] = 'conflicting'
        record['id'] = identity('name-knowledge', record)
        if record['status'] != 'complete':
            held.append(dict(reason='name_knowledge_' + record['status'], material=record['material'], record=record['id']))

    result = dict(protocol=PROTOCOL, archive=local, raw_output=text, completed=completed,
                materials=materials, name_knowledge=knowledge, held=held,
                receipt=dict(protocol=PROTOCOL, source=source_key, bindings=receipts,
                    contextual_bindings=nearby.finish(), model_calls=0,
                    generated_role_prose=False, direct_writer_delivery=False))
    if normalizations:
        result['receipt']['normalizations'] = normalizations
    return result


def role_view(result, entity):
    """Reference-only view. System source/name assertions require an explicit consumer.

    No source text or unknown names enter this view. Record order is transport
    order, not proof of chronology; temporal notes remain system annotations.
    """
    if result.get('protocol') != PROTOCOL:
        raise ValueError('wrong role-view protocol')
    rows = []
    for node in result['materials']:
        if node['status'] != 'bound':
            continue
        matches = [r for r in node['acquisitions'] if entity in r['subject']['entities']]
        if matches:
            rows.append(dict(material=node['id'], interaction=node['interaction'],
                acquisition_modes=list(dict.fromkeys(r['meaning'] for r in matches)),
                annotation_ref=node['id'], ordering='transport_order_only'))
    return dict(protocol=PROTOCOL, subject=entity, material_refs=rows,
                consumer_contract='structured_source_scope_and_cognition_required',
                ready_for_direct_writer=False)
