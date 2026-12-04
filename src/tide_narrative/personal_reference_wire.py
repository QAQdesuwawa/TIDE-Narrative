"""Expand explicit personal reference tokens; never replace ordinary names."""
import re

TOKEN=re.compile(r'\{\{([^{}]+)\}\}')

def expand(archive,text):
    from .semantic_materials_r74 import EvidenceLocator, normalize_relation_lines
    locator=EvidenceLocator(archive);definitions={};output=[];receipts=[];issues=[]
    lines,normalizations=normalize_relation_lines(text)
    for n,raw in lines:
        line=raw.strip()
        if re.match(r'^称签[：:]',line):
            parts=re.split('[｜|]',re.split('[：:]',line,maxsplit=1)[1],maxsplit=4)
            parts=[p.strip() for p in parts]
            if len(parts)!=5 or not all(parts):
                issues.append(dict(line=n,reason='personal_reference_definition_shape',original=raw));continue
            handle,observer,target,label,quote=parts
            found,error=locator.locate(quote)
            if handle in definitions or error or TOKEN.search(label):
                issues.append(dict(line=n,reason='personal_reference_definition_conflict_or_evidence',original=raw));continue
            definitions[handle]=dict(observer=observer,target=target,label=label,quote=quote,line=n,evidence=found['refs'])
            continue
        match=re.match(r'^获取[：:]\s*(\S+)\s+([^｜|]+)[｜|](.*)$',line)
        if not match or not TOKEN.search(match[3]):
            output.append(raw);continue
        observer,mode,body=match.groups();used=[];error=None
        for token in TOKEN.finditer(body):
            handle=token[1].strip();definition=definitions.get(handle)
            if not definition or definition['observer']!=observer:
                error='personal_reference_unknown_or_observer_mismatch';break
            prefix=body[:token.start()]
            if any(prefix.rfind(a)>prefix.rfind(b) for a,b in [('“','”'),('「','」'),('『','』'),('‘','’')]) or prefix.count('"')%2:
                error='personal_reference_inside_quotation';break
            if handle not in used:used.append(handle)
        if error:
            issues.append(dict(line=n,reason=error,original=raw));continue
        rendered=TOKEN.sub(lambda m:definitions[m[1].strip()]['label'],body)
        output.append(f'获取：{observer} {mode.strip()}｜{rendered}')
        expanded_line=len(output);binding_lines=[]
        for handle in used:
            d=definitions[handle]
            output.append(f"称呼：{observer}｜{d['target']}｜{d['label']}｜{d['quote']}")
            binding_lines.append(len(output))
        receipts.append(dict(expanded_line=expanded_line,binding_lines=binding_lines,line=n,original=raw,rendered=rendered,handles=used,definition_lines=[definitions[h]['line'] for h in used]))
    return '\n'.join(output),dict(version='personal-reference-v1',definitions=definitions,expansions=receipts,issues=issues,normalizations=normalizations,unused_definitions=[h for h in definitions if not any(h in r['handles'] for r in receipts)])
