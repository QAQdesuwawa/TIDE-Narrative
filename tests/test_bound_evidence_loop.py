import unittest
from tide_narrative.bound_evidence_loop import BoundEvidenceLoop,run_bound_loop

class BoundLoopTest(unittest.TestCase):
    def test_read_availability_does_not_override_no_finalization(self):
        loop=self.fixture();loop.ready_to_close=lambda tasks:True
        phases=[]
        def invoke(payload,validate,turn):
            phases.append(payload['phase'])
            return validate(dict(calls=[dict(tool='read',id=('a','b')[turn])],decisions={})),{}
        result=run_bound_loop(loop,{'T':{}},{},invoke,max_calls=2,reserve_finalization=False)
        self.assertEqual(phases,['investigate','investigate'])
        self.assertEqual(result['stop_reason'],'budget_exhausted')
        self.assertEqual(len(result['history'][-1]['tool_results']),1)
    def test_resume_restores_read_proofs_and_history_without_model_reread(self):
        import json
        loop=self.fixture();tasks={'T':{}}
        def read(payload,validate,turn):
            return validate(dict(calls=[dict(tool='read',id='a')],decisions={})),{}
        first=run_bound_loop(loop,tasks,{},read,max_calls=2,reserve_finalization=False)
        saved=json.loads(json.dumps(first['checkpoint']))
        restored=self.fixture()
        def finish(payload,validate,turn):
            self.assertEqual(len(payload['history']),2)
            proof=payload['history'][0]['tool_results'][0]['result']['material'][0]['sources'][0]['proof_id']
            return validate(self.decision([proof])),{}
        second=run_bound_loop(restored,tasks,{},finish,max_calls=2,reserve_finalization=False,checkpoint=saved)
        self.assertEqual(second['status'],'completed')
        self.assertEqual(len(second['metrics']),1)
        changed=self.fixture();changed.scopes['a']['content']='changed'
        with self.assertRaisesRegex(ValueError,'source changed'):changed.restore_checkpoint(saved,tasks)
        with self.assertRaisesRegex(ValueError,'task changed'):self.fixture().restore_checkpoint(saved,{'T':{'target':'different'}})
    def test_budget_end_keeps_read_tools_and_pending_instead_of_forcing_submission(self):
        loop=self.fixture();phases=[]
        def invoke(payload,validate,turn):
            phases.append(payload['phase'])
            return validate(dict(calls=[dict(tool='read',id=('a','b')[turn])],decisions={})),{}
        result=run_bound_loop(loop,{'T':{}},{},invoke,max_calls=2,reserve_finalization=False)
        self.assertEqual(phases,['investigate','investigate'])
        self.assertEqual(result['pending'],['T'])
        self.assertEqual(len(result['history']),2)
        self.assertTrue(loop.proofs)
        self.assertEqual(result['stop_reason'],'budget_exhausted')
    def fixture(self):
        return BoundEvidenceLoop({i:dict(id=i,content='材料',source_refs=[dict(quote=q)]) for i,q in [('a','“原文啊……”'),('b','后来回忆')]},{},[dict(id='edge',earlier='a',later='b',evidence='旧凭据')])
    def decision(self,proofs,edges=[]):
        return dict(calls=[],decisions={'T':dict(status='connected',reason='语义依据',relation='recalls',evidence_ids=proofs,reused_edges=edges)})
    def test_exact_quote_local_binding(self):
        l=self.fixture();r=l.read(['a']);p=r[0]['sources'][0]['proof_id']
        d=l.accept(self.decision([p]),{'T':{}})
        self.assertEqual(d['decisions']['T']['evidence'][0]['quote'],'“原文啊……”')
    def test_unread_handle_and_unfollowed_edge_rejected(self):
        l=self.fixture();p=l.read(['b'])[0]['sources'][0]['proof_id']
        with self.assertRaises(ValueError):l.accept(self.decision(['fake']),{'T':{}})
        with self.assertRaises(ValueError):l.accept(self.decision([p],['edge']),{'T':{}})
        l.tool(dict(tool='follow',id='b'))
        self.assertEqual(l.accept(self.decision([p],['edge']),{'T':{}})['decisions']['T']['reused_chain_records'][0]['evidence'],'旧凭据')
    def test_final_slot_closes_tools(self):
        l=self.fixture()
        with self.assertRaises(ValueError):l.accept(dict(calls=[dict(tool='read',id='a')],decisions={}),{'T':{}},final=True)
    def test_reserve_final_slot_and_preserve_authority(self):
        l=self.fixture();initial=l.read(['b']);phases=[]
        def invoke(payload,validate,turn):
            phases.append(payload['phase'])
            data=dict(calls=[dict(tool='follow',id='b')],decisions={}) if turn==0 else self.decision([initial[0]['sources'][0]['proof_id']],['edge'])
            return validate(data),dict(new_calls=0)
        r=run_bound_loop(l,{'T':{}},initial,invoke,max_calls=2)
        self.assertEqual(phases,['investigate','finalize'])
        self.assertFalse(r['character_memory_updated'])
        self.assertEqual(r['followed_edges'],['edge'])

    def test_omitted_empty_calls_preserves_decisions_and_input(self):
        l=self.fixture();p=l.read(['a'])[0]['sources'][0]['proof_id']
        raw=self.decision([p]);raw.pop('calls')
        out=l.accept(raw,{'T':{}},final=True)
        self.assertEqual(out['calls'],[])
        self.assertNotIn('calls',raw)
        self.assertEqual(out['decisions']['T']['status'],'connected')
    def test_missing_decisions_is_not_invented(self):
        l=self.fixture()
        for raw in ({},{'calls':[]},{'decisions':{}},{'decisions':{'T':{}},'extra':'x'}):
            with self.assertRaises(ValueError):l.accept(raw,{'T':{}},final=True)

    def test_absent_reuse_list_means_no_claimed_edges(self):
        l=self.fixture();p=l.read(['a'])[0]['sources'][0]['proof_id']
        raw=self.decision([p]);raw['decisions']['T'].pop('reused_edges')
        out=l.accept(raw,{'T':{}},final=True)
        self.assertEqual(out['decisions']['T']['reused_edges'],[])
        self.assertNotIn('reused_edges',raw['decisions']['T'])

    def test_tool_only_envelope_restores_empty_decisions(self):
        from tide_narrative.bound_evidence_loop import normalize_envelope
        data={'calls':[{'tool':'read','id':'a'}]}
        self.assertEqual({'calls':data['calls'],'decisions':{}},normalize_envelope(data))
        self.assertEqual({'calls':'invalid'},normalize_envelope({'calls':'invalid'}))
