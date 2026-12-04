import unittest
import tempfile
from pathlib import Path
from copy import deepcopy
from tide_narrative.role_source_index import adapt, export, record_assessments
from tide_narrative.layered_index import LayeredIndex


class BridgeTests(unittest.TestCase):
    def sample(self):
        e=dict(id='entry', actions=['未说出口的计划'], selections=[],
            phase_references=[], temporal_notes=['昨天或更早，未定'],
            pending=['对象尚未明确'], name_knowledge=[], status='unbound')
        return dict(protocol='role-source-v1', archive=dict(entities=[], units=[], scenes=[]),
            raw_output='original', interactions=[dict(id='interaction', roles=[dict(
                id='role', surface='她', subject=dict(entities=[], status='unbound'),
                system_only=False, entries=[e])])])

    def test_unknown_material_roundtrip_and_immutable_input(self):
        source=self.sample(); before=deepcopy(source)
        with tempfile.TemporaryDirectory() as d:
            path=Path(d)/'index.sqlite'; index=LayeredIndex(path)
            bridge=adapt(source); index.ingest('v', bridge)
            from tide_narrative.scene_linking import SceneLinking
            self.assertEqual(SceneLinking(index,['v']).retrieval_policy,'typed_multiroute_v1')
            result=export(index,['v']); index.close()
            index=LayeredIndex(path)
            self.assertEqual(result,export(index,['v']))
            self.assertEqual(source,before)
            self.assertEqual(result['groups'][0]['role'],source['interactions'][0]['roles'][0])
            self.assertEqual(bridge['deliveries'],[])
            self.assertEqual(result['confirmed_connections'],[])
            self.assertEqual(len(index.browse('v','scene')),1)
            index.close()

    def test_system_material_keeps_boundary(self):
        source=self.sample(); source['interactions'][0]['roles'][0]['system_only']=True
        bridge=adapt(source)
        self.assertTrue(bridge['nodes'][0]['role_source']['system_only'])
        self.assertFalse(bridge['nodes'][0]['acquisitions'])
        self.assertEqual(bridge['nodes'][0]['role_source']['entry']['pending'],['对象尚未明确'])

    def test_assessed_gap_is_persisted_without_inventing_direction(self):
        import json
        with tempfile.TemporaryDirectory() as d:
            index=LayeredIndex(Path(d)/'index.sqlite')
            index.ingest('v',adapt(self.sample()))
            task=dict(target=json.dumps(['v','event','entry']))
            tasks={'assessed':task,'not_yet':task}
            result=dict(page_assessments={'assessed':dict(decision=dict(
                status='unresolved',remaining=['缺少日期'],connections=[]))})
            record_assessments(index,tasks,result)
            record_assessments(index,tasks,result)
            rows=export(index,['v'])['linkage_assessments']
            self.assertEqual(len(rows),2)
            self.assertEqual(rows[0]['judgment_state'],'assessed')
            self.assertEqual(rows[1]['judgment_state'],'not_assessed')
            self.assertEqual(rows[0]['remaining'],['缺少日期'])
            self.assertTrue(all(r['direction']=='undetermined' for r in rows))
            index.close()
