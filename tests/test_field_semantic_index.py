import unittest
from tide_narrative.field_semantic_index import FieldSemanticIndex, from_role_package
from tide_narrative.retrieval import SemanticResult


class Fake:
    def search(self, query, documents):
        self.documents = documents
        return SemanticResult({k: .7 for k in documents})


class FieldIndexTests(unittest.TestCase):
    def row(self, id='a'):
        return dict(id=id, source={'case': id}, content='顾客请求换货',
                    fields=[dict(kind='交互', text='顾客请求更换损坏商品', path='interaction')])

    def test_timeless_fallback_and_source(self):
        r=self.row(); r.pop('fields')
        result=FieldSemanticIndex([r]).search('退换', Fake())
        self.assertEqual(result['hits'][0]['score'], .7)
        self.assertEqual(result['hits'][0]['source'], {'case':'a'})
        self.assertEqual(result['inferred_edges'], [])

    def test_no_implicit_role_permission(self):
        with self.assertRaises(ValueError):
            FieldSemanticIndex([self.row()]).search('问题', Fake(), mode='role_candidates')

    def test_excluded_never_embedded(self):
        secret=self.row('secret');secret['content']='隐藏真名';secret['fields']=[]
        backend=Fake()
        result=FieldSemanticIndex([self.row(),secret]).search('问题',backend,
                    mode='role_candidates',allowed={'a'})
        self.assertNotIn('隐藏真名',str(backend.documents))
        self.assertEqual(result['excluded'],1)

    def test_duplicate_field_cannot_boost(self):
        a=self.row();b=self.row('b');b['fields']*=10
        hits=FieldSemanticIndex([a,b]).search('问题',Fake())['hits']
        self.assertEqual(hits[0]['score'],hits[1]['score'])
        self.assertEqual(len(hits[0]['matches']),len(hits[1]['matches']))

    def test_similar_people_not_merged(self):
        hits=FieldSemanticIndex([self.row('甲'),self.row('乙')]).search('问题',Fake())['hits']
        self.assertEqual(len(hits),2)

    def test_unknown_scope_errors(self):
        with self.assertRaises(ValueError): FieldSemanticIndex([self.row()]).views({'wrong'})

    def test_system_hint_discovery_only(self):
        row=self.row();row['fields'].append(dict(kind='称呼记录线索',text='幕后真名',path='names/0',system_only=True))
        backend=Fake();index=FieldSemanticIndex([row])
        index.search('姓名',backend,mode='role_candidates',allowed={'a'})
        self.assertNotIn('幕后真名',str(backend.documents))
        index.search('姓名',backend)
        self.assertIn('幕后真名',str(backend.documents))

    def test_system_material_not_role(self):
        r=self.row();r['metadata']={'system_only':True}
        with self.assertRaises(ValueError):
            FieldSemanticIndex([r]).search('问题',Fake(),mode='role_candidates',allowed={'a'})

    def test_adapter_keeps_uncertain_hints_without_grant(self):
        package={'linked_materials':{'groups':[dict(version='v',interaction='i',role=dict(
            id='r',surface='甲',system_only=False,entries=[dict(id='e',actions=['甲听说消息'],
            modes=['听到'],name_knowledge=[dict(status='unresolved_scope',known=['某人'],unknown=[])])]))]}}
        records=from_role_package(package)
        self.assertEqual({f['kind'] for f in records[0]['fields']}, {'角色经历','取得方式','称呼记录线索'})
        self.assertTrue(records[0]['fields'][-1]['system_only'])
        self.assertNotIn('unresolved_scope', '\n'.join(FieldSemanticIndex(records).views(system_hints=False)[0].values()))


if __name__=='__main__': unittest.main()
