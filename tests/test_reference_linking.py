import unittest
from tide_narrative.reference_linking import ReferenceLinking
from tide_narrative.semantic_materials_r74 import accept,character_view
from tide_narrative.retrieval import SemanticResult

class Search:
    def search(self,q,documents):
        return SemanticResult({k:float('访客' in v) for k,v in documents.items()})

class Tests(unittest.TestCase):
    def setup_loop(self):
        archive=dict(units=[dict(id='u',text='两名访客甲和乙听见明天集合。甲暗想藏信。')],entities=[dict(id='a',names=['甲']),dict(id='b',names=['乙'])],model_subject_bindings={'甲':'a','乙':'b'},scenes=[])
        raw='内容：明天集合。\n依据：两名访客甲和乙听见明天集合。\n获取：访客 auditory｜明天集合。\n内容：甲暗想藏信。\n依据：甲暗想藏信。\n归属：甲 mental\n【完成】'
        return ReferenceLinking(accept(archive,raw),'test',semantic=Search())

    def test_retrieval_decision_replay_reuse(self):
        loop=self.setup_loop();tid=next(iter(loop.tasks));packet=loop.prepare(tid)
        self.assertIn('acquisitions',packet['task']['query'])
        self.assertTrue(loop.proofs)
        proof=next(iter(loop.proofs))
        decision=dict(calls=[],decisions={tid:dict(status='connected',connection_kind='group_members',members=['a','b'],reason='fixture explicit members',evidence_ids=[proof],reused_edges=[])})
        after=loop.apply(decision)
        self.assertEqual(['明天集合。'],[x['content'] for x in character_view(after,'b')])
        self.assertEqual(1,len(after['stage_three_binding_receipts']))
        next_loop=ReferenceLinking(after,'next',semantic=Search())
        self.assertFalse(next_loop.tasks);self.assertTrue(next_loop.reused)

    def test_retrieval_alone_does_not_bind(self):
        loop=self.setup_loop();loop.prepare(next(iter(loop.tasks)))
        self.assertFalse(character_view(loop.result,'b'))
        with self.assertRaises(ValueError):
            loop.apply(dict(calls=[],decisions={next(iter(loop.tasks)):dict(status='connected',connection_kind='group_members',members=['b'],reason='invalid',evidence_ids=['invented'],reused_edges=[])}))

    def test_existing_loop_budget_and_no_extra_audit(self):
        loop=self.setup_loop();calls=[]
        def invoke(payload,validator,turn):
            calls.append(turn)
            tid=next(iter(payload['tasks']))
            proof=next(iter(loop.proofs))
            return validator(dict(calls=[],decisions={tid:dict(status='connected',connection_kind='group_members',members=['b'],reason='fixture',evidence_ids=[proof],reused_edges=[])})),dict(fixture=True)
        output=loop.run(invoke,max_calls=2)
        self.assertEqual([0],calls)
        self.assertEqual(['明天集合。'],[d['content'] for d in character_view(output['result'],'b')])
        reuse=ReferenceLinking(output['result'],'again',semantic=Search()).run(invoke,max_calls=2)
        self.assertEqual('reused',reuse['loop']['status']);self.assertEqual([0],calls)

    def test_world_is_system_subject_not_identity_task(self):
        loop=self.setup_loop();a=loop.result['archive']
        raw='内容：本地制度。\n依据：甲暗想藏信。\n归属：world described\n【完成】'
        r=accept(a,raw)
        self.assertEqual('world',r['nodes'][0]['owners'][0]['entity'])
        self.assertFalse(r['deliveries'])
        self.assertFalse(ReferenceLinking(r,'test').tasks)

    def test_explicit_rejection_survives_reload(self):
        from tide_narrative.nearby_references import reject_context_bindings
        import json
        loop=self.setup_loop();tid=next(iter(loop.tasks));loop.prepare(tid)
        result=loop.apply(dict(calls=[],decisions={tid:dict(status='connected',connection_kind='group_members',members=['b'],reason='fixture',evidence_ids=[next(iter(loop.proofs))],reused_edges=[])}))
        bid=result['archive']['context_bindings'][0]['id']
        fixed=reject_context_bindings(result,[bid],reason='test rejection')
        self.assertFalse(character_view(fixed,'b'))
        self.assertIn(tid,ReferenceLinking(json.loads(json.dumps(fixed)),'again').tasks)
        self.assertEqual(result['archive']['context_bindings'],fixed['archive']['context_bindings'])

    def test_context_expands_existing_stage_without_cross_scene(self):
        loop=self.setup_loop();a=loop.result['archive']
        a['units']=[dict(id='head',text='乙站在旁边。'),dict(id='gap',text='过了一会。')]+a['units']+[dict(id='end',text='乙反驳了通知。'),dict(id='other',text='别处丙独处。')]
        a['scenes']=[dict(id='s',units=['head','gap','u','end'],phases=[dict(id='p',units=['head','gap','u','end'],placement='current',relation_to_previous='unknown')]),dict(id='s2',units=['other'],phases=[dict(id='q',units=['other'],placement='current',relation_to_previous='unknown')])]
        new=ReferenceLinking(accept(a,loop.result['raw_output']),'test')
        tid=next(iter(new.tasks));packet=new.assemble_packet(tid,{})
        self.assertEqual(['head','gap','u','end'],packet['context_receipt']['units'])
        self.assertFalse(character_view(new.result,'b'))
