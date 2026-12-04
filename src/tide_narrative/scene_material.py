"""Scene context for first-pass materials, without event or temporal graphs."""
from copy import deepcopy
from .rough_material import SYSTEM as BASE, VERSION as V9, parse_rough

VERSION = 'narrative-scene-material-v10'
SYSTEM = BASE.replace('返回JSON：{"materials":', '返回JSON：{"scenes":[],"materials":').replace(
    '"id":"m1","subjects"', '"id":"m1","scene":"s1或null","subjects"')
SYSTEM = SYSTEM.replace('返回JSON：', '''以场景作为这些材料的共同背景：大致什么时候、在哪里、哪些人物在场。一个场景可容纳多条动作、心理、话语和物品描述，靠近镜子等场景内移动通常仍在同一场景，不按动作另建场景。原文明写时间地点变化时再区分，资料不足可保持粗略或未知。
scenes每项为{"id":"s1","time":"原文支持的时间或未知","place":"原文支持的地点或未知","participants":["原文在该场景的人物"],"sources":["u0001"]}。材料的scene引用其内容所在场景，无法定位可为null。场景是整理背景，不是一次事件，也不表示同场所有人都知道每件事。
“现在想起”属于当前场景；所回忆的旧事不因此发生在当前地点。若一条材料主要记录旧事，可引用能确定的旧场景，或留null，并在正文保留谁回忆、谁的旧事及原文时间。过去场景不需要补出精确日期地点；当前记忆中的人物也不自动成为现场人物。物件的描述和变化留在各自材料中，不另建物品档案。

返回JSON：''')


def parse_scene(obj, units):
    if not isinstance(obj,dict) or set(obj)!={'schema','scenes','materials'} or obj['schema']!=VERSION:
        raise ValueError('scene material contract')
    if not isinstance(obj['scenes'],list) or not isinstance(obj['materials'],list):
        raise ValueError('scene arrays')
    lookup={u['id']:u for u in units}; scenes={}
    for s in obj['scenes']:
        if not isinstance(s,dict) or set(s)!={'id','time','place','participants','sources'}:
            raise ValueError('scene fields')
        if any(not isinstance(s[k],str) or not s[k].strip() for k in ('id','time','place')) or s['id'] in scenes:
            raise ValueError('scene identity or description')
        for k in ('participants','sources'):
            if not isinstance(s[k],list) or any(not isinstance(x,str) or not x.strip() for x in s[k]):
                raise ValueError('scene '+k)
        if not s['sources'] or any(x not in lookup for x in s['sources']):raise ValueError('scene source')
        scenes[s['id']]={**deepcopy(s),'evidence':[{'unit':x,'span':[lookup[x]['start'],lookup[x]['end']],'原文':lookup[x]['text']} for x in s['sources']]}
    flat=[]; refs=[]
    for m in obj['materials']:
        if not isinstance(m,dict) or 'scene' not in m:raise ValueError('material scene field')
        ref=m['scene']
        if ref is not None and (not isinstance(ref,str) or ref not in scenes):raise ValueError('material scene reference')
        flat.append({k:deepcopy(v) for k,v in m.items() if k!='scene'});refs.append(ref)
    result=parse_rough({'schema':V9,'materials':flat},units)
    result['schema']=VERSION;result['scenes']=list(scenes.values())
    for m,ref in zip(result['materials'],refs):m['scene']=ref
    return result
