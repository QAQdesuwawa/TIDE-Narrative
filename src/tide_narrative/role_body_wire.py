"""One model-written body per role view; legacy storage wrapping is local."""
import re
from copy import deepcopy


def lower(text):
    out, blocks, issues = [], [], []
    active = None
    group = 0

    def flush():
        nonlocal active
        if active is None:
            return
        if not active['body']:
            issues.append(dict(reason='role_body_missing', line=active['line']))
            active = None
            return
        out.append('内容：' + active['body'])
        # Only the model's chosen role receives this unchanged body.
        if active['kind'] == 'role':
            mode = '、'.join(active['modes']) or 'unspecified'
            out.extend([f"获取：{active['subject']} {mode}", '取得：同内容'])
        out.extend(active['metadata'])
        blocks.append(deepcopy(active))
        active = None

    for n, raw in enumerate(text.splitlines(), 1):
        line = raw.strip()
        if line == '【交互】':
            flush()
            group += 1
            out.append(line)
            continue
        head = re.match(r'^(角色|系统补充)[：:]\s*(.+)$', line)
        if head:
            flush()
            active = dict(kind='role' if head[1]=='角色' else 'system_supplement',
                subject=head[2].strip(), line=n, group=group, body='', modes=[], metadata=[])
            continue
        if line == '【完成】' or re.match(r'^(称呼认知|主体)[：:]', line):
            flush()
            out.append(raw)
            continue
        field = re.match(r'^(正文|获取|内容|取得)[：:]\s*(.*)$', line)
        if field:
            if active is None:
                issues.append(dict(reason='role_field_without_context', line=n, original=raw))
            elif field[1] == '正文':
                if active['body']:
                    # A second body is another view item for the same role, not an overwrite.
                    previous = active
                    flush()
                    active = dict(kind=previous['kind'], subject=previous['subject'],
                                  line=n, group=group, body='', modes=[], metadata=[])
                active['body'] = field[2]
            elif field[1] == '获取':
                active['modes'].append(field[2])
            else:
                issues.append(dict(reason='mixed_body_protocol', line=n, original=raw))
            continue
        if active is not None:
            if line:
                active['metadata'].append(raw)
        else:
            out.append(raw)
    flush()
    return '\n'.join(out), dict(version='role-body-v1', blocks=blocks, issues=issues)


def accept_role_body(archive, text):
    from .personal_surface_wire import accept_surface
    wire, receipt = lower(text)
    local = deepcopy(archive)
    local['personal_delivery_policy'] = 'role-body-v1'
    result = accept_surface(local, wire)
    if len(result['nodes']) != len(receipt['blocks']):
        receipt['issues'].append(dict(reason='role_body_node_count', blocks=len(receipt['blocks']),
                                      nodes=len(result['nodes'])))
    else:
        for node, block in zip(result['nodes'], receipt['blocks']):
            node['content_scope'] = block['kind']
            node['view_subject'] = block['subject']
            node['role_body_source_line'] = block['line']
    # Do not interpret other actors/objects in one role's body as missing recipients.
    result['acquisition_coverage'] = []
    result['acquisition_coverage_status'] = 'role_views_explicit_interaction_coverage_not_inferred'
    result.update(raw_output=text, role_body_lowered_output=wire, role_body_receipt=receipt)
    result['held'].extend(dict(x, blocks_content=False) for x in receipt['issues'])
    if receipt['issues']:
        result['processing_status'] = 'partial'
    from .source_coverage import receipt as source_receipt
    result['source_coverage_receipt']=source_receipt(archive,result)
    return result
