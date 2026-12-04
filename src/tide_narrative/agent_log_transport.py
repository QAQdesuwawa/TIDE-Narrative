"""Explicit log transport metadata, separate from semantic role acquisition."""
from copy import deepcopy
import hashlib
import re


def attach(archive, config, *, perspective, namespace):
    result=deepcopy(archive)
    agents={n['node_args']['agent_name']:n['node_args'] for n in config['nodes'] if 'agent_name' in n.get('node_args',{})}
    if perspective not in agents:raise ValueError('unknown recording perspective')
    ids={name:'agent:'+hashlib.sha256((namespace+'\0'+name).encode()).hexdigest()[:24] for name in agents}
    entities=result.setdefault('entities',[])
    bindings=result.setdefault('model_subject_bindings',{})
    for name,uid in ids.items():
        if name in bindings and bindings[name]!=uid:raise ValueError('existing identity conflict')
        if not any(e['id']==uid for e in entities):entities.append(dict(id=uid,names=[name]))
        bindings[name]=uid
    routes=[]
    for unit in result['units']:
        text=unit['text']
        for name,args in agents.items():
            header=f'[初始化配置；私有 goal 字段；接收 agent：{name}]\n'
            if text.startswith(header):
                body=text[len(header):]
                if body!=args['goal'].split('\n\n')[0]:raise ValueError('goal source mismatch')
                routes.append(dict(source=unit['id'],start=len(header),end=len(text),kind='private_goal',recipients=[ids[name]],basis='configuration.goal',quote=body))
        if text.startswith('[交互记录；'):
            offset=text.index('\n')+1
            for line in text[offset:].splitlines(keepends=True):
                speaker,sep,_=line.partition(':')
                if speaker=='system':
                    recipients=[ids[perspective]];kind='private_feedback'
                elif sep and speaker in agents:
                    channel=agents[speaker]['output_channel']
                    recipients=[ids[n] for n,a in agents.items() if n==speaker or channel in a['input_text_channels']]
                    kind='channel_message'
                else:offset+=len(line);continue
                routes.append(dict(source=unit['id'],start=offset,end=offset+len(line.rstrip('\r\n')),kind=kind,recipients=recipients,basis='recording_perspective' if speaker=='system' else 'configuration.channels',quote=line.rstrip('\r\n')))
                offset+=len(line)
    result['source_transport']=dict(version='agent-log-transport-v1',namespace=namespace,agents=ids,routes=routes,semantic_acquisition_inferred=False)
    result['coverage_receipt']=dict(source_units_indexed=True,semantic_coverage_verified=False)
    return result


def registered_subject(surface, archive):
    bindings=archive.get('model_subject_bindings',{})
    if surface in bindings:return bindings[surface]
    # Parse a known output heading decoration, never arbitrary parentheses or aliases.
    match=re.fullmatch(r'(.+)[（(]对(.+)发言的接收[）)]',surface)
    agents=archive.get('source_transport',{}).get('agents',{})
    if match and match[1] in agents and match[2] in agents:return agents[match[1]]


def locate_goal(quote, subject, archive, locator):
    def clean(v):return ''.join(c for c in v if not c.isspace() and c not in '\"\'“”‘’')
    routes=archive.get('source_transport',{}).get('routes',[])
    matching=[r for r in routes if r['kind']=='private_goal' and r['recipients']==[subject] and clean(r['quote'])==clean(quote)]
    if len(matching)!=1:return None
    r=matching[0]
    start=next(a for a,b,uid in locator.mapping if uid==r['source'])
    found,error=locator.locate(quote,(start+r['start'],start+r['end']))
    if found:found['method']='confirmed_private_goal_recipient'
    return found


def scope_receipt(entry, subject, archive):
    routes=archive.get('source_transport',{}).get('routes',[])
    mismatches=[]
    def clean(v):return ''.join(c for c in v if not c.isspace() and c not in '\"\'“”‘’')
    # Identical repeated receipts have ambiguous positions but may still have
    # one authoritative private recipient. Retain candidate spans, not a fake bind.
    for unresolved in entry.get('unresolved_selections',[]):
        candidates=[r for r in routes if clean(r['quote'])==clean(unresolved['anchor'])]
        if candidates and all(r['kind'].startswith('private_') and subject not in r['recipients'] for r in candidates):
            for r in candidates:
                mismatches.append(dict({k:deepcopy(r[k]) for k in ('source','start','end','kind','recipients','basis')},position_status='ambiguous_candidate'))
    for selection in entry['selections']:
        for ref in selection['source_refs']:
            for route in routes:
                if route['source']==ref['source'] and route['start']<ref['end'] and ref['start']<route['end'] and route['kind'].startswith('private_') and subject not in route['recipients']:
                    mismatches.append({k:deepcopy(route[k]) for k in ('source','start','end','kind','recipients','basis')})
    return dict(status='requires_scope_resolution' if mismatches else 'no_detected_private_route_conflict',conflicts=mismatches,
        semantic_acquisition_verified=False,automatic_reassignment=False)
