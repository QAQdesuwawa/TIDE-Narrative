"""Lossless role-source bridge to the existing third-stage retrieval index.

Index rows are role-scoped materials, not newly inferred objective events.
Legacy deliveries stay empty: consumers use the original role entries below.
"""
from copy import deepcopy
import json


def record_assessments(index, tasks, result):
    """Persist judged gaps separately from never-assessed/pending tasks."""
    from .pipeline import digest
    assessments = result.get('page_assessments', {})
    decisions = result.get('decisions', {})
    with index.db:
        index.db.execute('CREATE TABLE IF NOT EXISTS role_source_assessments '
            '(id TEXT PRIMARY KEY, task TEXT, payload TEXT)')
        for tid, task in tasks.items():
            judgment = decisions.get(tid) or assessments.get(tid, {}).get('decision')
            row = dict(task=deepcopy(task), judgment=deepcopy(judgment),
                judgment_state='assessed' if judgment else 'not_assessed',
                direction='confirmed_as_recorded' if judgment and judgment.get('receipt_ids') else 'undetermined',
                remaining=deepcopy((judgment or {}).get('remaining', [])),
                material_retained=True)
            index.db.execute('INSERT OR IGNORE INTO role_source_assessments VALUES (?,?,?)',
                (digest([tid,row]),tid,json.dumps(row,ensure_ascii=False)))


def adapt(result):
    if result.get('protocol') != 'role-source-v1':
        raise ValueError('role-source-v1 required')
    nodes = []
    for interaction in result['interactions']:
        for role in interaction['roles']:
            for entry in role['entries']:
                refs = [deepcopy(ref) for selection in entry['selections']
                        for ref in selection['source_refs']]
                content = '\n'.join(entry['actions'])
                nodes.append(dict(id=entry['id'], content=content, evidence=refs,
                    content_policy='role_meaning_only', evidence_policy='system_evidence_not_character_knowledge',
                    owners=[], objects=[], acquisitions=[],
                    time_context=deepcopy(entry.get('phase_references', [])),
                    temporal_notes=deepcopy(entry.get('temporal_notes', [])),
                    status='retained', pending_fields=deepcopy(entry.get('pending', [])),
                    role_source=dict(interaction=interaction['id'], role=role['id'],
                        surface=role['surface'], subject=deepcopy(role['subject']),
                        system_only=role['system_only'], entry=deepcopy(entry)),
                    authority='stored_role_material_not_new_world_fact'))
    return dict(protocol='role-source-index-v1', archive=deepcopy(result['archive']),
        nodes=nodes, deliveries=[], raw_output=result['raw_output'],
        role_source_original=deepcopy(result),
        adapter_receipt=dict(original_protocol=result['protocol'], entries=len(nodes),
            generated_acquisitions=0, inferred_time_edges=0, model_calls=0))


def export(index, versions):
    """Return all scoped entries, including unlocated or unconnected fragments."""
    from .scene_linking import SceneLinking, key
    loop = SceneLinking(index, versions)
    groups = []
    for version in versions:
        snapshot = json.loads(index.db.execute(
            'SELECT payload FROM snapshots WHERE version=?', (version,)).fetchone()[0])
        original = snapshot['role_source_original']
        for interaction in original['interactions']:
            for role in interaction['roles']:
                groups.append(dict(version=version, interaction=interaction['id'],
                    role=deepcopy(role), material_refs=[key(version, 'event', e['id'])
                        for e in role['entries']]))
    assessments=[]
    if index.db.execute("SELECT 1 FROM sqlite_master WHERE name='role_source_assessments'").fetchone():
        from .receipt_validity import invalid
        blocked=invalid(index)
        for tid,payload in index.db.execute('SELECT task,payload FROM role_source_assessments ORDER BY rowid'):
            row=json.loads(payload)
            if json.loads(row['task']['target'])[0] not in versions:
                continue
            receipts=(row.get('judgment') or {}).get('receipt_ids',[])
            if any(rid in blocked for rid in receipts):
                row['direction']='undetermined'
                row['invalidated_receipts']={rid:blocked[rid] for rid in receipts if rid in blocked}
            assessments.append(dict(task_id=tid,**row))
    return dict(schema='role-source-linked-materials-v1', groups=groups,
        confirmed_connections=deepcopy(loop.confirmed), placement=loop.placement_index(),
        linkage_assessments=assessments,
        order='original role navigation with explicit partial temporal constraints',
        unknown_direction_policy='retained_and_retrievable',
        system_material_policy='separate; not automatically acquired by characters',
        ready_for_direct_writer=False, measurement_executed=False)
