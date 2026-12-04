import unittest
from copy import deepcopy
from tide_narrative.graph_retrieval_trial import expand, fuse


class TrialTests(unittest.TestCase):
    def test_explicit_scope_cannot_expand_to_excluded_nodes(self):
        edges = [dict(earlier='a', later='secret', relation='after')]
        old = deepcopy(edges)
        self.assertEqual(set(expand({'a': 1., 'secret': 1.}, edges, allowed={'a'})), {'a'})
        self.assertEqual(edges, old)

    def test_unlinked_material_remains_retrievable(self):
        self.assertGreater(expand({'a': 1., 'fragment': 1.}, [])['fragment'], 0)

    def test_duplicate_edges_do_not_amplify_score(self):
        e = dict(earlier='a', later='b', relation='event_reference')
        self.assertEqual(expand({'a': 1., 'b': .1}, [e]), expand({'a': 1., 'b': .1}, [e, e]))

    def test_fields_are_ranking_not_visibility(self):
        self.assertEqual(set(fuse({'a': .5, 'b': .1}, {'a': 0, 'b': 0}, {'a': 0, 'b': 1})), {'a', 'b'})
