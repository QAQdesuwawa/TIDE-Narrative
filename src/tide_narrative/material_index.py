"""Immutable extraction identities and replaceable display numbering."""
import hashlib,json

def build_index(extraction,records):
    entries=[];seen=set()
    for n,r in enumerate(records,1):
        key=r['event_id']
        if key in seen:raise ValueError('duplicate indexed identity')
        seen.add(key)
        stable='ev-'+hashlib.sha256((extraction+'\0'+key).encode()).hexdigest()[:24]
        entries.append({'stable_id':stable,'source_id':key,'display_number':n})
    version=hashlib.sha256(json.dumps(entries,sort_keys=True).encode()).hexdigest()[:16]
    return {'version':version,'extraction':extraction,'display_order_is_not_time':True,'entries':entries}
