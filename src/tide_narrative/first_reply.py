"""Conservative transport normalization; semantic fields remain unchanged."""
import json


def parse_first_reply(text):
    raw=text.strip();audit=[]
    try:
        data=json.loads(raw)
    except json.JSONDecodeError as error:
        # Only close structurally open containers at EOF; never finish strings/values.
        stack=[];quoted=False;escaped=False
        for c in raw:
            if quoted:
                if escaped:escaped=False
                elif c=='\\':escaped=True
                elif c=='"':quoted=False
            elif c=='"':quoted=True
            elif c in '[{':stack.append(c)
            elif c in ']}':
                if not stack or stack.pop()!=('[' if c==']' else '{'):raise error
        if quoted or not stack or error.pos!=len(raw):raise error
        suffix=''.join(']' if c=='[' else '}' for c in reversed(stack))
        data=json.loads(raw+suffix)
        audit.append({'kind':'close_containers_at_eof','suffix':suffix})
    if isinstance(data,dict) and data.get('version')=='r60' and set(data)=={'version','scenes'}:
        scenes=data['scenes']
        # Ownership is fixed by the protocol, not guessed from content.
        if isinstance(scenes,list) and len(scenes)==1 and set(scenes[0])=={'units','time_notes','phases','world'}:
            data['world']=scenes[0].pop('world')
            audit.append({'kind':'world_to_protocol_root','from':'scenes[0].world'})
    if isinstance(data,dict) and data.get('version')=='r60':
        # Optional empty transport extensions carry no semantic value. Preserve
        # nonempty unknown fields for the strict validator to report.
        for i, scene in enumerate(data.get('scenes', [])):
            if not isinstance(scene, dict):continue
            for j, phase in enumerate(scene.get('phases', [])):
                if not isinstance(phase, dict):continue
                for k, env in enumerate(phase.get('environment', [])):
                    if not isinstance(env, dict):continue
                    for field in list(env):
                        if field not in {'units','kind','content'} and env[field] in ('', None, [], {}):
                            value=env.pop(field)
                            audit.append(dict(kind='omit_empty_extension',path=f'scenes[{i}].phases[{j}].environment[{k}].{field}',value=value))
        if data.get('type') == 'json_object':
            data.pop('type')
            audit.append({'kind':'remove_transport_metadata','field':'type','value':'json_object'})
        scenes=data.get('scenes',[])
        if isinstance(scenes,list):
            for i,scene in enumerate(scenes):
                if not isinstance(scene,dict):continue
                for key in list(scene):
                    if key not in {'units','time_notes','phases','world'} and scene[key] is None:
                        scene.pop(key)
                        audit.append({'kind':'omit_null_extension','path':f'scenes[{i}].{key}','value':None})
            nested=[(i,x) for i,x in enumerate(scenes) if isinstance(x,dict) and 'world' in x]
            if nested and 'world' not in data and all(isinstance(x['world'],list) for _,x in nested):
                data['world']=[]
                for i,scene in nested:
                    rows=scene.pop('world');data['world'].extend(rows)
                    audit.append({'kind':'world_to_protocol_root','from':f'scenes[{i}].world','count':len(rows)})
    return data,audit
