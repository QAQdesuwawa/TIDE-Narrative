"""Keep explicit collective expressions without inventing their membership."""
import re
from hashlib import sha256


def preserve_group(archive, name, source, line, raw):
    # Surface collective forms only; unknown personal names retain their old status.
    collective=re.search(r'(?:群众|人群|众人|大众|大家|群体|一群\S+|众多\S+|几位\S+|几名\S+|在场\S+|围观\S+|\S+们)$',name)
    if not collective or source in (None,'__unbound__') or name in {'系统','world','environment'}:return None
    units={u['id']:u for u in archive['units']}
    if source not in units:return None
    unit=units[source]
    sources=[m['source'] for m in unit['mapping']] if unit.get('temporary_scope') else [source]
    scenes=[s['id'] for s in archive.get('scenes',[]) if set(sources)<=set(s['units'])]
    # No semantic merger between scenes; retain unresolved expression per source otherwise.
    scope=scenes[0] if len(scenes)==1 else source
    namespace=sha256(repr([(u['id'],u['text']) for u in archive['units'] if not u.get('temporary_scope')]).encode()).hexdigest()[:20]
    identity='group:'+sha256(repr((namespace,scope,name)).encode()).hexdigest()[:20]
    existing=next((e for e in archive['entities'] if e['id']==identity),None)
    occurrence={'line':line,'source_units':sources,'model_text':raw}
    if existing:
        if occurrence not in existing['occurrences']:existing['occurrences'].append(occurrence)
    else:
        archive['entities'].append({'id':identity,'names':[name],'kind':'group','membership_status':'unestablished',
            'members':[],'scope':scope,'identity_basis':'model_collective_expression','occurrences':[occurrence]})
    return identity
