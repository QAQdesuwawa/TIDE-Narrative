"""Typed semantic views over existing material. Retrieval is not authorization.

No required timeline, novel chapter or event graph. Values are caller-owned
semantic records; this module never extracts new facts from their prose.
"""
from copy import deepcopy
import json


class FieldSemanticIndex:
    def __init__(self, records):
        self.records = {}
        for row in records:
            if not row.get('id') or not row.get('source') or not row.get('content', '').strip():
                raise ValueError('id, source and content required')
            if row['id'] in self.records:
                raise ValueError('duplicate material id')
            self.records[row['id']] = deepcopy(row)

    def views(self, allowed=None, *, system_hints=True):
        selected = set(self.records) if allowed is None else set(allowed)
        if selected - self.records.keys():
            raise ValueError('unknown allowed material')
        views, refs = {}, {}
        for rid, row in self.records.items():
            if rid not in selected:
                continue
            fields, seen = [], set()
            for field in row.get('fields', []):
                if field.get('system_only') and not system_hints:
                    continue
                kind, value = field['kind'], field['text'].strip()
                if not value or (kind, value) in seen:
                    continue
                seen.add((kind, value))
                fields.append(field)
            entries = [('full', row['content'], ['content'])]
            for field in fields:
                entries.append((field['kind'], f"{field['kind']}：{field['text']}",
                                [field['path']]))
            if fields:
                joint = '\n'.join(f"{f['kind']}：{f['text']}" for f in fields)
                entries.append(('joint', joint, [f['path'] for f in fields]))
            for i, (kind, text, paths) in enumerate(entries):
                key = json.dumps([rid, i], ensure_ascii=False)
                views[key] = text
                refs[key] = dict(material=rid, kind=kind, paths=paths)
        return views, refs

    def search(self, query, semantic, *, mode='discovery', allowed=None):
        if mode not in {'discovery', 'role_candidates'}:
            raise ValueError('query mode')
        if mode == 'role_candidates' and allowed is None:
            raise ValueError('role scope requires explicit caller-authorized material ids')
        if mode == 'role_candidates' and any(self.records.get(k, {}).get('metadata', {}).get('system_only')
                                              for k in allowed):
            raise ValueError('system-only material cannot become role memory')
        views, refs = self.views(allowed, system_hints=mode == 'discovery')
        if not views:
            return dict(hits=[], authority='retrieval_candidates_only', excluded=len(self.records))
        scores = semantic.search(query, views).scores
        if set(scores) != set(views):
            raise ValueError('semantic coverage mismatch')
        by_parent = {}
        for key, score in scores.items():
            ref = refs[key]
            by_parent.setdefault(ref['material'], []).append(dict(view=key, score=score, **ref))
        hits = []
        for rid, matches in by_parent.items():
            full = next(m['score'] for m in matches if m['kind'] == 'full')
            joint = next((m['score'] for m in matches if m['kind'] == 'joint'), full)
            kinds = {}
            for match in matches:
                if match['kind'] not in {'full', 'joint'}:
                    kinds.setdefault(match['kind'], []).append(match['score'])
            # Experimental equal family contribution: repeated fields do not add votes.
            field_score = sum(max(v) for v in kinds.values()) / len(kinds) if kinds else full
            score = .5 * full + .25 * joint + .25 * field_score
            row = self.records[rid]
            hits.append(dict(id=rid, score=score, full_score=full, joint_score=joint,
                field_score=field_score, matches=sorted(matches, key=lambda m: -m['score']),
                source=deepcopy(row['source']), metadata=deepcopy(row.get('metadata', {}))))
        hits.sort(key=lambda h: (-h['score'], h['id']))
        return dict(hits=hits, excluded=len(self.records)-len(hits),
            authority='retrieval_candidates_only', time_policy='caller_scope_optional_no_inferred_time',
            aggregation='experimental_0.5_full_0.25_joint_0.25_field_family_mean',
            inferred_edges=[], views=views, view_refs=refs)


def from_role_package(package):
    """Entry-grain views; optional entry fields never reassigned to individual actions."""
    records = []
    for group in package['linked_materials']['groups']:
        role = group['role']
        for entry in role['entries']:
            content = '\n'.join(entry['actions'])
            if not content.strip():
                continue
            rid = json.dumps([group['version'], entry['id']], ensure_ascii=False)
            fields = [dict(kind='角色经历', text=f"{role['surface']}：{action}",
                           path=f'actions/{i}') for i, action in enumerate(entry['actions'])]
            # Existing meanings only. Unresolved names are evidence, not knowledge grants.
            for i, note in enumerate(entry.get('temporal_notes', [])):
                if isinstance(note, str):
                    fields.append(dict(kind='时间说明', text=note, path=f'temporal_notes/{i}'))
            for i, mode in enumerate(entry.get('modes', [])):
                if isinstance(mode, str):
                    fields.append(dict(kind='取得方式', text=f"{role['surface']}：{mode}",
                                       path=f'modes/{i}'))
            for i, name in enumerate(entry.get('name_knowledge', [])):
                # Unresolved scopes still help system discovery; never become a grant.
                text = (f"观察者：{role['surface']}；原称呼范围：{name.get('raw_scope', '')}；"
                        f"已记录知道的叫法：{'、'.join(name.get('known', []))}；"
                        f"已记录不知道的叫法：{'、'.join(name.get('unknown', []))}；"
                        f"绑定状态：{name.get('status', 'unknown')}")
                fields.append(dict(kind='称呼记录线索', text=text, system_only=True,
                                   path=f'name_knowledge/{i}'))
            for i, ref in enumerate(entry.get('referents', [])):
                fields.append(dict(kind='指代记录线索',
                    text=f"{ref.get('expression', '')}：{ref.get('target_surface', '')}",
                    system_only=True, path=f'referents/{i}'))
            records.append(dict(id=rid, content=content, fields=fields,
                source=dict(version=group['version'], interaction=group['interaction'],
                            role=role['id'], entry=entry['id']),
                metadata=dict(role_surface=role['surface'], system_only=role['system_only'],
                              time_status='not_resolved_here',
                              phases=deepcopy(entry.get('phase_references', [])))))
    return records
