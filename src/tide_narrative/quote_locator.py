"""Conservative, source-local quote location; never fuzzy semantic repair."""
import re
from copy import deepcopy

def locate(text, quote):
    def matches(parts):
        found=[]
        def walk(i,end,path):
            if len(found)>1:return
            if i==len(parts):found.append(path);return
            pos=text.find(parts[i],end)
            while pos>=0 and len(found)<2:
                walk(i+1,pos+len(parts[i]),path+[[pos,pos+len(parts[i])]])
                pos=text.find(parts[i],pos+1)
        walk(0,0,[])
        return found
    if not isinstance(quote,str) or not quote.strip():return dict(status='unlocated')
    exact=matches([quote])
    if exact:
        return dict(status='located',method='exact',spans=exact[0]) if len(exact)==1 else dict(status='ambiguous')
    q=quote.strip();pairs={'“':'”','‘':'’','"':'"',"'":"'"}
    if len(q)>=2 and q[0] in pairs and q[-1]==pairs[q[0]]:q=q[1:-1]
    parts=[p.strip() for p in re.split(r'…+|\.{3,}',q) if p.strip()]
    if not parts:return dict(status='unlocated')
    hits=matches(parts)
    if len(hits)!=1:return dict(status='ambiguous' if hits else 'unlocated')
    return dict(status='located',method='ellipsis_segments' if len(parts)>1 or q!=parts[0] else 'outer_quotes',spans=hits[0])

def reduce_quotes(data,payload,allowed_dependencies=None):
    result=deepcopy(data);audit=[];held={}
    texts={s['id']:s['content'] for s in payload['context']['sources']}
    texts.update({u['id']:u['text'] for u in payload['units']})
    texts.update({m['id']:m['content'] for m in data['materials']})
    for c in result['claims']:
        if allowed_dependencies is not None and any(d not in allowed_dependencies for d in c.get('depends',[])):
            held[c['id']]='unaccepted_dependency'
        for field,owner in [('evidence',c),('delivered',c['value'])]:
            if field not in owner:continue
            fragments=[]
            for e in owner[field]:
                text=texts.get(e['source'])
                located=locate(text,e['quote']) if text is not None else dict(status='unknown_source')
                audit.append(dict(claim=c['id'],field=field,source=e['source'],original_quote=e['quote'],**located))
                if located['status']!='located':held[c['id']]='quote_'+located['status'];continue
                for a,b in located['spans']:
                    fragments.append(dict(source=e['source'],quote=text[a:b],span=[a,b]))
            owner[field]=fragments
    # Propagate only explicit dependencies; do not infer semantic dependence.
    changed=True
    while changed:
        changed=False
        for c in result['claims']:
            deps=c.get('depends',[])+[c['value'][f] for f in ('interaction','extends','scene') if c['value'].get(f)]
            if c['id'] not in held and any(d in held for d in deps):
                held[c['id']]='held_dependency';changed=True
    result['claims']=[c for c in result['claims'] if c['id'] not in held]
    deferred_revoke=result['revoke'] if held else []
    if held:result['revoke']=[]
    return result,dict(version='source-local-v1',locations=audit,held=held,deferred_revoke=deferred_revoke)


def locate_head_tail(text, quote, allow_short=True):
    """R44: endpoints include the entire intervening text; no fuzzy matching."""
    if not isinstance(quote,str) or not quote.strip():return dict(status='unlocated')
    q=quote.strip()
    def occurrences(part):
        at=text.find(part)
        while at>=0:
            yield at
            at=text.find(part,at+1)
    exact=list(occurrences(q))
    if exact:
        return dict(status='located',method='exact',spans=[[exact[0],exact[0]+len(q)]]) if len(exact)==1 else dict(status='ambiguous')
    def match_endpoints(head, tail):
        # Keep minimal complete envelopes, not longer cross-occurrence wrappers.
        # Disjoint matches remain ambiguous; no distance threshold or semantics.
        from bisect import bisect_left
        tails=list(occurrences(tail));hits=[];minimum_end=None
        for start in reversed(list(occurrences(head))):
            pos=bisect_left(tails,start+len(head))
            if pos==len(tails):continue
            end=tails[pos]+len(tail)
            if minimum_end is None or end<minimum_end:
                hits.append([start,end]);minimum_end=end
        if len(hits)>1:return dict(status='ambiguous')
        return dict(status='located',method='head_tail_full',spans=hits) if hits else dict(status='unlocated')
    # Keep explicit extended endpoints for existing disambiguated citations.
    parts=re.split(r'…+|\.{3,}',q)
    if len(parts)>2 and all(parts):
        hits=[]
        for start in occurrences(parts[0]):
            end=start+len(parts[0])
            for part in parts[1:]:
                pos=text.find(part,end)
                if pos<0:break
                end=pos+len(part)
            else:hits.append([start,end])
        minimal=[];minimum_end=None
        for start,end in reversed(hits):
            if minimum_end is None or end<minimum_end:
                minimal.append([start,end]);minimum_end=end
        if len(minimal)==1:return dict(status='located',method='all_explicit_fragments_minimal_envelope',spans=minimal)
        if minimal:return dict(status='ambiguous')
        # An abbreviated citation may contain optional intermediate snippets.
        # Preserve its complete explicit endpoints before falling back to three
        # characters; the short fallback can otherwise shrink it to one sentence.
        endpoints=match_endpoints(parts[0],parts[-1])
        if endpoints['status']!='unlocated':
            return dict(endpoints,method='explicit_endpoints_full_envelope')
    if len(parts)==2 and bool(parts[0]) and bool(parts[1]):
        result=match_endpoints(*parts)
        if result['status']!='unlocated':return result
        # Both explicit endpoints exist but cannot form a forward envelope.
        # Shortening them would silently select a different occurrence.
        if parts[0] in text and parts[1] in text:return dict(status='unlocated')
    # R46: the middle is formatting, not evidence. Exact endpoint characters
    # and a unique source-local span remain required, even without a separator.
    if allow_short and len(q)>=6:
        return match_endpoints(q[:3],q[-3:])
    return dict(status='unlocated')


def locate_compatible(text, quote):
    """R66: tolerate quote glyphs/formatting, retain original text coordinates."""
    # Prefer all explicit endpoint characters, including normalized cross-block
    # citations, before a short legacy fallback can match a repeated name.
    strong=locate_head_tail(text,quote,allow_short=False)
    if strong['status']!='unlocated':return strong
    if not isinstance(quote,str):return strong
    for ignored in (set(),set('“”‘’「」『』\"\'')):
        kept=[(i,c) for i,c in enumerate(text) if not c.isspace() and c not in ignored]
        clean=''.join(c for _,c in kept)
        q=''.join(c for c in quote if not c.isspace() and c not in ignored)
        normalized=locate_head_tail(clean,q,allow_short=False)
        if normalized['status']=='ambiguous':return normalized
        if normalized['status']=='located':
            return dict(status='located',method='explicit_quote_format_normalized',
                        spans=[[kept[a][0],kept[b-1][0]+1] for a,b in normalized['spans']])
        endpoints=re.split(r'…+|\.{3,}',q)
        if len(endpoints)==2 and all(endpoints) and all(p in clean for p in endpoints):
            return dict(status='unlocated')
    direct=locate_head_tail(text,quote)
    if direct['status']!='unlocated':return direct
    if not isinstance(quote,str):return direct
    # Multiple ellipses still select the whole envelope; internal fragments
    # corroborate ordering, not separate discontiguous delivered ranges.
    fragments=[p.strip() for p in re.split(r'…+|\.{3,}',quote.strip()) if p.strip()]
    if len(fragments)>2:
        envelope=locate_head_tail(text,fragments[0]+'…'+fragments[-1])
        if envelope['status']=='ambiguous':return envelope
        if envelope['status']=='located':
            a,b=envelope['spans'][0];cursor=a+len(fragments[0]);valid=True
            for piece in fragments[1:-1]:
                pos=text.find(piece,cursor,b-len(fragments[-1]))
                if pos<0:valid=False;break
                cursor=pos+len(piece)
            if valid:return dict(envelope,method='multi_ellipsis_envelope')
    ignored=set('“”‘’「」『』\"\'')
    def normalized(value):
        pairs=[(i,c) for i,c in enumerate(value) if c not in ignored and not c.isspace()]
        return ''.join(c for _,c in pairs),[i for i,_ in pairs]
    clean,positions=normalized(text);q,_=normalized(quote)
    if not q:return direct
    result=locate_head_tail(clean,q)
    if result['status']=='unlocated' and len(q)>1 and q[-1] in '，。！？；,.!?;':
        # A copied clause can have a sentence-final mark instead of the source
        # comma. Every preceding character must match, at a real punctuation
        # boundary; preserve source punctuation and reject multiple candidates.
        stem=q[:-1];hits=[];cursor=clean.find(stem)
        while cursor>=0:
            end=cursor+len(stem)
            if end<len(clean) and clean[end] in '，。！？；,.!?;':
                hits.append([cursor,end+1])
                if len(hits)>1:return dict(status='ambiguous')
            cursor=clean.find(stem,cursor+1)
        if hits:
            a,b=hits[0]
            return dict(status='located',method='literal_clause_terminal_punctuation',
                        spans=[[positions[a],positions[b-1]+1]])
    if result['status']!='located':return result
    return {'status':'located','method':'quote_format_normalized',
            'spans':[[positions[a],positions[b-1]+1] for a,b in result['spans']]}
