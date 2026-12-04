"""Portable upstream archive. No downstream measurement or delivery semantics."""
from copy import deepcopy
import json
from .pipeline import digest
from .role_source_index import export
from .scene_linking import SceneLinking

SCHEMA = 'role-source-archive-package-v1'


def build(index, versions):
    versions = list(dict.fromkeys(versions))
    archives = {}
    for version in versions:
        row = index.db.execute('SELECT payload FROM snapshots WHERE version=?', (version,)).fetchone()
        if row is None:
            raise KeyError(version)
        snapshot = json.loads(row[0])
        if snapshot.get('protocol') != 'role-source-index-v1':
            raise ValueError('role-source snapshot required')
        archives[version] = deepcopy(snapshot['archive'])
    linked = export(index, versions)
    loop = SceneLinking(index, versions)
    result = dict(schema=SCHEMA, versions=versions, linked_materials=linked,
        archives=archives, endpoints=deepcopy(loop.scopes),
        confirmed_receipts=deepcopy(list(loop.reused.values())),
        authority=dict(system_archive_only=True, measurement_executed=False,
            memory_committed=False, ready_for_direct_writer=False,
            downstream_protocol='not_defined_here'))
    result['fingerprint'] = digest(result)
    verify(result)
    return result


def verify(package):
    body = {k: v for k, v in package.items() if k != 'fingerprint'}
    if package.get('schema') != SCHEMA or package.get('fingerprint') != digest(body):
        raise ValueError('archive package fingerprint differs')
    endpoints = package['endpoints']
    for group in package['linked_materials']['groups']:
        if len(group['material_refs']) != len(group['role']['entries']):
            raise ValueError('role material count differs')
        for ref, entry in zip(group['material_refs'], group['role']['entries']):
            endpoint = endpoints[ref]
            if json.loads(ref) != [group['version'], 'event', entry['id']]:
                raise ValueError('role endpoint differs')
            if endpoint['content'] != '\n'.join(entry['actions']):
                raise ValueError('role content differs')
    for edge in package['linked_materials']['confirmed_connections']:
        if edge['earlier'] not in endpoints or edge['later'] not in endpoints:
            raise ValueError('confirmed endpoint missing')
    return package


def _trace(package, version, ref):
    archive = package['archives'][version]
    units = {u['id']: u for u in archive['units']}
    source = units.get(ref.get('source'))
    result = dict(reference=deepcopy(ref), version=version,
        authority='system_evidence_not_character_content')
    if source is None:
        return dict(result, status='unresolved', reason='source_missing')
    start, end = ref.get('start'), ref.get('end')
    if (type(start) is not int or type(end) is not int or
            not 0 <= start < end <= len(source['text']) or
            source['text'][start:end] != ref.get('quote')):
        return dict(result, status='unresolved', reason='source_span_differs')
    result.update(status='bound', source_unit=deepcopy(source))
    mapping = archive.get('cleaned_source_map', {}).get(source['id'])
    if mapping is not None:
        originals = {u['id']: u for u in archive.get('original_archive', {}).get('units', [])}
        ids = mapping.get('original_units', [])
        result['original_provenance'] = dict(mapping=deepcopy(mapping),
            units=[deepcopy(originals[i]) for i in ids if i in originals],
            missing_units=[i for i in ids if i not in originals],
            precision=mapping.get('precision', 'source-unit'))
    else:
        result['original_provenance'] = dict(status='no_cleaned_mapping_declared')
    return result


def read_material(package, material_ref):
    """Read one exact endpoint with evidence; never automatically follow edges."""
    verify(package)
    endpoint = package['endpoints'][material_ref]
    version = json.loads(material_ref)[0]
    edges = [deepcopy(e) for e in package['linked_materials']['confirmed_connections']
             if material_ref in (e['earlier'], e['later'])]
    entry = endpoint.get('metadata', {}).get('role_source', {}).get('entry', {})
    supporting = [r for item in entry.get('references', []) for r in item.get('source_refs', [])]
    return dict(material_ref=material_ref, endpoint=deepcopy(endpoint),
        evidence=[_trace(package, r.get('version', version), r) for r in endpoint['source_refs']],
        supporting_evidence=[_trace(package, version, r) for r in supporting],
        retained_selections=deepcopy(entry.get('selections', [])),
        retained_references=deepcopy(entry.get('references', [])),
        connections=edges, authority='system_inspection_only')


def read_group(package, version, interaction, role):
    """Exact local role group, not inferred cross-version character identity."""
    verify(package)
    matches = [g for g in package['linked_materials']['groups']
               if (g['version'], g['interaction'], g['role']['id']) == (version, interaction, role)]
    if len(matches) != 1:
        raise KeyError((version, interaction, role))
    group = matches[0]
    return dict(group=deepcopy(group),
        content=[dict(material_ref=ref, actions=deepcopy(entry['actions']))
                 for ref, entry in zip(group['material_refs'], group['role']['entries'])],
        system_only=group['role']['system_only'],
        authority='upstream_role_material_not_committed_memory')
