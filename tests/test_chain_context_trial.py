import unittest
from copy import deepcopy
from tide_narrative.chain_context_trial import retrieve, chain_catalog, source_navigation


class ChainTests(unittest.TestCase):
    def test_unknown_previous_is_navigation_only(self):
        from tide_narrative.scene_linking import key
        a,b=key('v','environment','a'),key('v','environment','b')
        package={'endpoints':{a:dict(layer='environment',metadata={'phase':{}}),
            b:dict(layer='environment',metadata={'phase':dict(previous='a',relation_to_previous='unknown')})}}
        edges=source_navigation(package,{a,b})
        self.assertEqual(edges[0]['relation'],'source_previous_pointer')
        self.assertEqual(len(chain_catalog({a,b},edges)),2)
        self.assertEqual(retrieve([b],{a:1,b:2},edges,allowed={a,b})['ids'],[b,a])

    def test_direction_path_and_no_secret_traversal(self):
        edges=[dict(id='ab',earlier='a',later='b',relation='after'),
               dict(id='sb',earlier='secret',later='b',relation='event_reference')]
        before=deepcopy(edges)
        result=retrieve(['b'],{'a':.1,'b':1.,'secret':2.},edges,allowed={'a','b'})
        self.assertEqual(result['ids'],['b','a'])
        self.assertEqual(result['paths']['a']['steps'][0]['direction'],'incoming')
        self.assertEqual(edges,before)

    def test_whole_chain_not_dumped(self):
        scores={str(i):1. for i in range(100)}
        edges=[dict(id=str(i),earlier=str(i),later=str(i+1),relation='after') for i in range(99)]
        result=retrieve(['50'],scores,edges,allowed=scores,max_items=4,max_hops=2)
        self.assertEqual(len(result['ids']),4)
        self.assertEqual(len(chain_catalog(scores,edges)[0]['members']),100)
        self.assertFalse(result['character_delivery'])

    def test_unlinked_seed_kept_and_duplicate_seed_deduped(self):
        self.assertEqual(retrieve(['x','x'],{'x':1.},[],allowed={'x'})['ids'],['x'])

    def test_budget_and_cycles_terminate(self):
        edges=[dict(id='ab',earlier='a',later='b',relation='event_reference'),
               dict(id='ba',earlier='b',later='a',relation='event_reference')]
        self.assertEqual(len(retrieve(['a'],{'a':1.,'b':1.},edges,allowed={'a','b'})['ids']),2)
