"""Append-only invalidation of connection receipts and their dependencies."""
import json
from .pipeline import digest


def stored(index):
    if not index.db.execute("SELECT 1 FROM sqlite_master WHERE name='scene_decisions'").fetchone():return []
    return [json.loads(r[0]) for r in index.db.execute('SELECT payload FROM scene_decisions ORDER BY rowid')]


def invalid(index, receipts=()):
    rows={r['id']:r for r in stored(index)}
    rows.update({r['id']:r for r in receipts})
    blocked={}
    if index.db.execute("SELECT 1 FROM sqlite_master WHERE name='connection_invalidations'").fetchone():
        for rid,reason in index.db.execute('SELECT receipt_id,reason FROM connection_invalidations ORDER BY rowid'):
            blocked[rid]=dict(reason=reason,dependencies=[])
    changed=True
    while changed:
        changed=False
        for rid,r in rows.items():
            if rid in blocked:continue
            deps=r.get('decision',{}).get('reused_edges',[])
            bad=[d for d in deps if d in blocked or (d.startswith(('scene-link:','chain-reuse:','accepted-reference:')) and d not in rows)]
            if bad:
                blocked[rid]=dict(reason='invalid_or_missing_dependency',dependencies=bad);changed=True
    return blocked


def active(index,receipts):
    receipts=list(receipts);blocked=invalid(index,receipts)
    return [r for r in receipts if r['id'] not in blocked]


def invalidate(index,receipt_id,reason):
    if receipt_id not in {r['id'] for r in stored(index)}:raise KeyError(receipt_id)
    if not reason.strip():raise ValueError('invalidation requires reason')
    with index.db:
        index.db.execute('CREATE TABLE IF NOT EXISTS connection_invalidations (id TEXT PRIMARY KEY, receipt_id TEXT, reason TEXT)')
        index.db.execute('INSERT OR IGNORE INTO connection_invalidations VALUES (?,?,?)',
            ('invalidation:'+digest([receipt_id,reason]),receipt_id,reason))
    return invalid(index)
