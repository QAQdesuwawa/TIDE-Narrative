"""Offline source/timeline checks only; no semantic inference or runtime dependency."""
import hashlib

def validate(source, material, timeline):
    assert hashlib.sha256(source.encode()).hexdigest() == timeline['source_sha256'], 'source changed'
    rows = material['相关记忆（按发生顺序）']
    records = timeline['records']
    assert len(rows) == len(records)
    ids = [r['event_id'] for r in records]
    assert len(set(ids)) == len(ids)
    assert sorted(r['material_index'] for r in records) == list(range(len(rows)))
    for rec in records:
        a,b = rec['source_span']
        assert 0 <= a < b <= len(source)
        assert source[a:b] == rec['source_quote'], 'source quote mismatch'
        parts = rows[rec['material_index']]['原事件片段']
        assert [p['片段'] for p in parts] == list(range(1,len(parts)+1))
        assert len(parts) == len(rec['fragment_spans'])
        for part, loc in zip(parts,rec['fragment_spans']):
            c,d = loc['span']
            assert a <= c < d <= b, 'fragment outside parent'
            assert loc['fragment'] == part['片段']
            assert source[c:d] == part['原文'], 'fragment quote mismatch'
            assert part['材料性质'] in {'动作记录','表现记录','话语记录'}
            assert ('说话者' if part['材料性质']=='话语记录' else '记录主体') in part
    graph = {i:[] for i in ids}
    for a,b in timeline['before']:
        assert a in graph and b in graph and a != b
        graph[a].append(b)
    active, done = set(), set()
    def visit(x):
        assert x not in active, 'time cycle'
        if x in done:return
        active.add(x)
        for y in graph[x]:visit(y)
        active.remove(x);done.add(x)
    for x in ids:visit(x)
    for row in timeline['overlap']:
        assert row['event'] in graph
        assert all(i in graph for i in row['interval_events'])
        assert row['evidence'] in source
    for row in timeline['knowledge']:
        assert row['event'] in graph and row['evidence'] in source
    return {'events':len(rows),'fragments':sum(len(r['原事件片段']) for r in rows),'checks':'source, spans, identities, temporal DAG, explicit overlap; not semantic truth'}
