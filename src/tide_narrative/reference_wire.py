"""Lossless repeated-value interning for the stage-three reading packet.

No semantic similarity, truncation, ranking cap, or recipient selection.
"""
import json
from collections import Counter
from copy import deepcopy


def canonical(value):
    return json.dumps(value,ensure_ascii=False,sort_keys=True,separators=(',',':'))


def pack(payload):
    counts=Counter();values={}
    def scan(v):
        if isinstance(v,(dict,list,str)):
            k=canonical(v)
            # Wire overhead optimization only, never a material selection limit.
            if len(k)>=80:counts[k]+=1;values[k]=v
        if isinstance(v,dict):
            for x in v.values():scan(x)
        elif isinstance(v,list):
            for x in v:scan(x)
    scan(payload)
    repeated=[k for k,n in counts.items() if n>1]
    # Deterministic shorter definitions first; references form an acyclic DAG.
    repeated.sort(key=lambda k:(len(k),k))
    ids={k:'v'+str(i+1) for i,k in enumerate(repeated)}
    def encode(v,root=False):
        if isinstance(v,(dict,list,str)):
            k=canonical(v)
            if not root and k in ids:return {'$ref':ids[k]}
        if isinstance(v,dict):return {k:encode(x) for k,x in v.items()}
        if isinstance(v,list):return [encode(x) for x in v]
        return v
    table={ids[k]:encode(values[k],True) for k in repeated}
    # Drop definitions hidden inside a larger shared value if no longer used.
    encoded=encode(payload);used=set()
    def visit(v):
        if isinstance(v,dict):
            if set(v)=={'$ref'}:
                key=v['$ref']
                if key not in used:used.add(key);visit(table[key])
            else:
                for x in v.values():visit(x)
        elif isinstance(v,list):
            for x in v:visit(x)
    visit(encoded)
    return dict(wire_format='shared-reading-packet-v1',
        reference_meaning='payload是完整任务。遇到单独的{$ref:键}，读取shared_values中该键的完整值，就等同原地出现这份内容；可嵌套引用。材料/人物/proof_id原标识保持原义。共享只是减少重复展示，不是缺失、摘要或新证据。',
        shared_values={k:v for k,v in table.items() if k in used},payload=encoded)


def unpack(packet):
    def read(v,path=()):
        if isinstance(v,dict):
            if set(v)=={'$ref'}:
                key=v['$ref']
                if key in path:raise ValueError('cyclic shared value')
                return read(packet['shared_values'][key],path+(key,))
            return {k:read(x,path) for k,x in v.items()}
        if isinstance(v,list):return [read(x,path) for x in v]
        return deepcopy(v)
    return read(packet['payload'])
