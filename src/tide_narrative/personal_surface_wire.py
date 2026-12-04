"""Wrap adjacent semantic fields locally; model text has no template tokens."""
import re


def semantic_list_items(value):
    """Split written list items without splitting their parenthetical notes."""
    pairs = {'（': '）', '(': ')', '「': '」', '『': '』', '“': '”', '[': ']', '【': '】'}
    stack, items, start = [], [], 0
    for i, char in enumerate(value):
        if char in pairs:
            stack.append(pairs[char])
        elif stack and char == stack[-1]:
            stack.pop()
        elif not stack and char in '、，,；;':
            items.append(value[start:i])
            start = i + 1
    items.append(value[start:])
    return [s.strip(' \t“”「」『』\"\'') for s in items if s.strip()]


def lower(text):
    from .semantic_materials_r74 import identity, normalize_relation_lines
    out, issues, bindings, sources = [], [], [], {}
    ctx = None
    content = ''
    knowledge, knowledge_ctx = [], None
    knowledge_section = False

    def bind(parts, line):
        label, target, quote = parts
        cleaned = re.sub(r'^(?:(?:可定位|原文)?依据[：:]\s*|原文(?=[“「『\"\']))+', '', quote)
        if cleaned != quote:
            normalizations.append(dict(line=line, field='指认', method='explicit_evidence_prefix',
                                       original=quote, normalized=cleaned))
            quote = cleaned
        body = ctx['body']
        annotated = re.fullmatch(r'(.+?)[（(]([^（）()]+)[）)]', label)
        if label not in body and annotated and annotated[2].strip() == target:
            surface = annotated[1].strip()
            if surface and surface in body:
                normalizations.append(dict(line=line, field='指认', method='surface_parenthetical_target',
                                           original=label, normalized=surface, target=target))
                label = surface
        if label not in body:
            issues.append(dict(line=line, reason='surface_not_in_acquired_content',
                               label=label, target=target, acquisition_line=ctx['input_line']))
            return
        out.append(f"称呼：{ctx['observer']}｜{target}｜{label}｜{quote}")
        sources[len(out)] = ctx['output_line']
        bindings.append(dict(id=identity('surface-binding', [ctx['input_line'], line, parts]),
                             line=line, acquisition_line=ctx['input_line'],
                             observer=ctx['observer'], target=target, label=label))

    def finish(line):
        nonlocal ctx
        if ctx:
            if ctx['output_line'] is None:
                issues.append(dict(line=line, reason='context_without_acquired_content',
                                   observer=ctx['observer']))
            for parts, n in ctx['pending']:
                issues.append(dict(line=n, reason='surface_without_acquired_content', parts=parts))
        ctx = None

    lines, normalizations = normalize_relation_lines(text)
    for n, raw in lines:
        line = raw.strip()
        if re.fullmatch(r'称呼认知[：:]\s*',line):
            finish(n)
            knowledge_section=True
            knowledge_ctx=None
            normalizations.append(dict(line=n,field='称呼认知',method='explicit_table_header',original=raw))
            continue
        if knowledge_section:
            if re.fullmatch(r'[^：:｜|]+[｜|][^：:｜|]+[｜|][^｜|]+',line):
                line='称呼认知：'+line
                normalizations.append(dict(line=n,field='称呼认知',method='row_under_explicit_table_header',original=raw,normalized=line))
            elif line and not re.match(r'^(知道|不知道)[：:]',line):
                knowledge_section=False
        if re.match(r'^称呼认知[：:]', line):
            finish(n)
            parts = [p.strip() for p in re.split('[｜|]', re.split('[：:]', line, maxsplit=1)[1], maxsplit=2)]
            knowledge_ctx = None
            if len(parts) == 3 and all(parts):
                for i, pattern in ((1, r'^所指(?:主体)?[：:]?\s*'), (2, r'^适用时段[：:]\s*')):
                    normalized = re.sub(pattern, '', parts[i])
                    if normalized and normalized != parts[i]:
                        normalizations.append(dict(line=n, field='称呼认知', method='explicit_field_prefix',
                                                   original=parts[i], normalized=normalized))
                        parts[i] = normalized
                knowledge_ctx = dict(id=identity('name-knowledge', [n, parts]),
                    observer=parts[0], target=parts[1], time_scope=parts[2],
                    line=n, before_output_line=len(out)+1, known=None, unknown=None,
                    authority='second_stage_semantic_proposal', source_lines=[raw])
                knowledge.append(knowledge_ctx)
            else:
                issues.append(dict(line=n, reason='name_knowledge_shape', original=raw))
            continue
        field = re.match(r'^(知道|不知道)[：:]\s*(.*)$', line)
        if field:
            if knowledge_ctx is None:
                issues.append(dict(line=n, reason='name_knowledge_without_context', original=raw))
            else:
                value = field[2].strip()
                labels = [] if value in ('无', '无。', '没有') else semantic_list_items(value)
                key = 'known' if field[1] == '知道' else 'unknown'
                if knowledge_ctx[key] is None:
                    knowledge_ctx[key] = []
                knowledge_ctx[key].extend(p for p in labels if p not in knowledge_ctx[key])
                knowledge_ctx['source_lines'].append(raw)
            continue
        if line:
            knowledge_ctx = None
        match = re.match(r'^获取[：:]\s*(\S+)\s+([^｜|]+)$', line)
        if match:
            finish(n)
            modes = match[2].strip()
            # In an explicit acquisition row mental means private awareness;
            # retain the original label in the normalization receipt.
            normalized = re.sub(r'(?<!\w)mental(?!\w)', 'internal', modes)
            if normalized != modes:
                normalizations.append(dict(line=n, field='获取', method='mental_acquisition_alias',
                                           original=raw, normalized=normalized))
            ctx = dict(observer=match[1], modes=normalized, pending=[],
                       body='', input_line=n, output_line=None)
            continue
        if re.match(r'^指认[：:]', line):
            parts = [s.strip() for s in re.split('[｜|]', re.split('[：:]', line, maxsplit=1)[1], maxsplit=2)]
            if ctx is None or len(parts) != 3 or not all(parts):
                issues.append(dict(line=n, reason='surface_context_or_shape', original=raw))
            elif ctx['output_line'] is None:
                ctx['pending'].append((parts, n))
            else:
                bind(parts, n)
            continue
        if re.match(r'^取得[：:]', line):
            if ctx is None:
                issues.append(dict(line=n, reason='acquired_content_without_context', original=raw))
                continue
            body = re.split('[：:]', line, maxsplit=1)[1].strip()
            out.append(f"获取：{ctx['observer']} {ctx['modes']}｜{body}")
            ctx.update(body=content if body == '同内容' else body,
                       input_line=n, output_line=len(out))
            pending, ctx['pending'] = ctx['pending'], []
            for parts, source_line in pending:
                bind(parts, source_line)
            continue
        if re.match(r'^(内容|正文|定位)[：:]|^【', line):
            finish(n)
            if re.match(r'^(内容|正文)[：:]', line):
                content = re.split('[：:]', line, maxsplit=1)[1].strip()
        if re.match(r'^主体[：:]', line):
            normalized = re.sub(r'([｜|])\s*(?:(?:可定位|原文)?依据[：:]\s*|原文(?=[“「『\"\']))+', r'\1', raw, count=1)
            if normalized != raw:
                normalizations.append(dict(line=n, field='主体', method='explicit_evidence_prefix', original=raw))
                raw = normalized
        out.append(raw)
    finish(len(text.splitlines()) + 1)
    receipt = dict(version='personal-surface-v1', bindings=bindings,
                   issues=issues, normalizations=normalizations)
    if knowledge:
        receipt['name_knowledge'] = knowledge
        for record in knowledge:
            if record['known'] is None or record['unknown'] is None:
                issues.append(dict(line=record['line'], reason='name_knowledge_incomplete',
                                   record=record['id']))
            overlap = set(record['known'] or []) & set(record['unknown'] or [])
            if overlap:
                issues.append(dict(line=record['line'], reason='name_knowledge_conflict',
                                   record=record['id'], labels=sorted(overlap)))
    return '\n'.join(out), sources, receipt


def accept_surface(archive, text):
    from copy import deepcopy
    from .semantic_materials_r74 import _accept_legacy
    lowered, sources, receipt = lower(text)
    local = deepcopy(archive)
    local['_personal_name_sources'] = sources
    result = _accept_legacy(local, lowered)
    result.update(raw_output=text, surface_lowered_output=lowered,
                  personal_surface_receipt=receipt)
    result['held'].extend(dict(x, blocks_content=False) for x in receipt['issues'])
    if receipt['issues']:
        result['processing_status'] = 'partial'
    return result
