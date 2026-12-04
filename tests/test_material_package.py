import json
import tempfile
import unittest
from pathlib import Path
from copy import deepcopy
import test_role_source_index as fixtures
from tide_narrative.layered_index import LayeredIndex
from tide_narrative.role_source_index import adapt
from tide_narrative.scene_linking import key
from tide_narrative.material_package import build, read_material, read_group, verify


class PackageTests(unittest.TestCase):
    def package(self):
        source = fixtures.BridgeTests().sample()
        source['archive'].update(units=[dict(id='clean', text='清洗材料')],
            original_archive=dict(units=[dict(id='raw', text='原始小说正文')]),
            cleaned_source_map={'clean': dict(original_units=['raw'], precision='source-unit')})
        entry = source['interactions'][0]['roles'][0]['entries'][0]
        entry['selections'] = [dict(source_refs=[dict(source='clean', start=0, end=4, quote='清洗材料')])]
        other = deepcopy(source)
        other['archive']['original_archive']['units'][0]['text'] = '另一章原文'
        other['interactions'][0]['roles'][0]['entries'][0]['actions'] = ['另一角色的私人思想']
        with tempfile.TemporaryDirectory() as d:
            index = LayeredIndex(Path(d) / 'index.sqlite')
            index.ingest('v1', adapt(source))
            index.ingest('v2', adapt(other))
            from tide_narrative.scene_linking import SceneLinking
            SceneLinking(index, ['v1', 'v2'])
            receipt = dict(id='fixture-link', task=dict(target=key('v2', 'event', 'entry')),
                decision=dict(status='connected', from_id=key('v1', 'event', 'entry'),
                    to_id=key('v2', 'event', 'entry'), relation='event_reference', evidence=[]))
            with index.db:
                index.db.execute('INSERT INTO scene_decisions VALUES (?,?,?)',
                    ('fixture-link', 'fixture-task', json.dumps(receipt)))
            result = build(index, ['v1', 'v2'])
            index.close()
        return json.loads(json.dumps(result))

    def test_portable_source_and_role_isolation(self):
        package = self.package()  # Original DB no longer exists.
        group = read_group(package, 'v1', 'interaction', 'role')
        self.assertEqual(group['content'][0]['actions'], ['未说出口的计划'])
        material = read_material(package, key('v1', 'event', 'entry'))
        self.assertEqual(material['evidence'][0]['original_provenance']['units'][0]['text'], '原始小说正文')
        self.assertEqual(material['evidence'][0]['original_provenance']['precision'], 'source-unit')
        self.assertEqual(read_material(package, key('v2', 'event', 'entry'))['evidence'][0]
                         ['original_provenance']['units'][0]['text'], '另一章原文')
        self.assertEqual(material['endpoint']['metadata']['role_source']['entry']['status'], 'unbound')
        self.assertFalse(package['authority']['memory_committed'])
        self.assertEqual(material['connections'][0]['relation'], 'event_reference')
        self.assertEqual(package['confirmed_receipts'][0]['id'], 'fixture-link')
        self.assertNotIn('另一角色的私人思想', str(group))
        placement = package['linked_materials']['placement']['materials'][key('v1', 'event', 'entry')]
        self.assertEqual(placement['must_precede'], [])

    def test_tampered_archive_is_rejected(self):
        package = self.package()
        package['archives']['v1']['original_archive']['units'][0]['text'] = '改写'
        with self.assertRaises(ValueError):
            verify(package)

    def test_missing_group_is_not_fuzzy_matched(self):
        with self.assertRaises(KeyError):
            read_group(self.package(), 'v1', 'interaction', 'unknown')

    def test_system_material_retains_boundary(self):
        source = fixtures.BridgeTests().sample()
        source['interactions'][0]['roles'][0]['system_only'] = True
        with tempfile.TemporaryDirectory() as d:
            index = LayeredIndex(Path(d) / 'db')
            index.ingest('v', adapt(source))
            package = build(index, ['v'])
            index.close()
        self.assertTrue(read_group(package, 'v', 'interaction', 'role')['system_only'])
        self.assertEqual(read_material(package, key('v', 'event', 'entry'))['evidence'], [])
