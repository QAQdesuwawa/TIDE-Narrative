"""Source-bound first-stage citations; no semantic rewriting."""
from copy import deepcopy
from .quote_locator import locate_head_tail

def bind_time_note(source, scene_units, note):
    if set(note)!={'refs','account','placement','relation_to_scene'}:raise ValueError('time ref fields')
    if not isinstance(note['account'],str) or not note['account'].strip():raise ValueError('time note account')
    if note['placement'] not in {'current','past','future','hypothetical','unknown'}:raise ValueError('time placement')
    if note['relation_to_scene'] not in {'before','during','after','unknown'}:raise ValueError('time relation')
    if not isinstance(note['refs'],list) or not note['refs']:raise ValueError('time refs')
    refs=[];texts=[]
    for ref in note['refs']:
        if set(ref)!={'unit','quote'} or ref['unit'] not in scene_units:raise ValueError('time ref source')
        u=source[ref['unit']];result=locate_head_tail(u['text'],ref['quote'])
        if result['status']!='located':raise ValueError('time ref '+result['status'])
        for start,end in result['spans']:
            text=u['text'][start:end];texts.append(text)
            refs.append(dict(source=u['id'],start=u['start']+start,end=u['start']+end,quote=text))
    return dict(account=note['account'],placement=note['placement'],relation_to_scene=note['relation_to_scene'],text=texts,source_refs=refs)
