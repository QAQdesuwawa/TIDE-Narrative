"""Receiver inheritance; only explicit local bindings, never semantic inference."""
import re
from .semantic_materials_r74 import identity

def lower(text):
    out=[];issues=[];receipts=[];ctx=None;known={}
    def finish(line):
        nonlocal ctx
        if ctx and not ctx['written']:
            issues.append(dict(line=line,reason='context_without_acquired_content',context=ctx))
        ctx=None
    for n,raw in enumerate(text.splitlines(),1):
        line=raw.strip()
        if re.match(r'^获取[：:]\s*[^｜|]+$',line):
            finish(n)
            value=re.split('[：:]',line,maxsplit=1)[1].strip().split(maxsplit=1)
            if len(value)!=2:
                issues.append(dict(line=n,reason='acquisition_context_shape',original=raw));continue
            ctx=dict(observer=value[0],modes=value[1],line=n,written=False)
            continue
        if re.match(r'^呈现[：:]',line):
            parts=[x.strip() for x in re.split('[｜|]',re.split('[：:]',line,maxsplit=1)[1],maxsplit=3)]
            if not ctx or len(parts)!=4 or not all(parts):
                issues.append(dict(line=n,reason='presentation_without_context_or_shape',original=raw));continue
            h,target,label,quote=parts
            key=(ctx['observer'],h);token=identity('presentation',key)
            known[key]=token
            out.append(f"称签：{token}｜{ctx['observer']}｜{target}｜{label}｜{quote}")
            receipts.append(dict(line=n,context_line=ctx['line'],observer=ctx['observer'],handle=h,lowered_handle=token))
            continue
        if re.match(r'^取得[：:]',line):
            if not ctx:
                issues.append(dict(line=n,reason='acquired_content_without_context',original=raw));continue
            body=re.split('[：:]',line,maxsplit=1)[1].strip()
            # Unknown handles retain an observer-scoped identity, so an existing
            # definition belonging to another recipient can never satisfy it.
            body=re.sub(r'\{\{([^{}]+)\}\}',lambda m:'{{'+known.get((ctx['observer'],m[1].strip()),identity('presentation',(ctx['observer'],m[1].strip())))+'}}',body)
            out.append(f"获取：{ctx['observer']} {ctx['modes']}｜{body}")
            ctx['written']=True
            continue
        if re.match(r'^(内容|正文|定位)[：:]|^【',line):finish(n)
        out.append(raw)
    finish(len(text.splitlines())+1)
    return '\n'.join(out),dict(version='acquisition-context-v1',bindings=receipts,issues=issues)
