import unittest
from types import SimpleNamespace
from tide_narrative.typed_retrieval import fuse,prepare
from tide_narrative.retrieval import SemanticResult
from tide_narrative.process_workflow import partition
from unittest.mock import patch


class Semantic:
    def search(self,q,docs):
        return SemanticResult({k:len(set(q)&set(v))/max(1,len(set(q)|set(v))) for k,v in docs.items()})


class TypedTests(unittest.TestCase):
    def test_duplicate_local_views_do_not_gain_votes(self):
        a=dict(process='甲去旧屋取物',environment='',actors='甲',local='甲推开了门进入旧屋')
        b=dict(process='乙去田地耕作',environment='',actors='乙',local='乙拿着锄头整理田地')
        r=fuse(a,{'a':a,'b':b},Semantic())
        changed=dict(a,local=a['local']+'。'+a['local'])
        self.assertEqual(r,fuse(changed,{'a':a,'b':b},Semantic()))
        self.assertEqual(r[0]['id'],'a')

    def test_empty_fields_do_not_create_routes(self):
        x=dict(process='材料',environment='',actors='',local='材料')
        routes=fuse(x,{'x':x},Semantic())[0]['routes']
        self.assertNotIn('environment',routes)
        self.assertNotIn('local',routes)

    def test_longer_confirmed_chain_seam_scheduled_first(self):
        scopes={s:dict(layer='scene',metadata={}) for s in ['a','b','c','d']}
        loop=SimpleNamespace(scopes=scopes,confirmed=[dict(earlier='a',later='b',relation='after'),dict(earlier='b',later='c',relation='continues')])
        tasks={'short':dict(target='d',kind='time_connection'),'long':dict(target='c',kind='time_connection')}
        self.assertEqual(list(partition(loop,tasks)['process_seams']),['long','short'])

    def test_frontiers_keep_parallel_branches_and_do_not_resend_interior(self):
        import json
        ids={s:json.dumps(['v','scene',s]) for s in ['a','b','c','d','target']}
        scopes={sid:dict(layer='scene',metadata={}) for sid in ids.values()}
        edges=[dict(earlier=ids[a],later=ids[b],relation='after') for a,b in [('a','b'),('b','c'),('b','d')]]
        loop=SimpleNamespace(scopes=scopes,confirmed=edges,versions=['v'],semantic=Semantic())
        saved=[];loop.bind_ranked_candidates=lambda t,rows,**kw:saved.extend(rows)
        view=dict(process='材料',local='材料',environment='',actors='')
        with patch('tide_narrative.typed_retrieval.views',return_value=view):
            r=prepare(loop,dict(target=ids['target'],retrieval_layer='scene',candidate_versions=['v']))
        self.assertEqual(set(saved),{ids['a'],ids['c'],ids['d']})
        self.assertFalse(r['establishes_relations'])
