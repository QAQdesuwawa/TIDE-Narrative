import unittest
from copy import deepcopy
from tide_narrative.first_source_restore import restore

class Tests(unittest.TestCase):
 def test_wrappers_lifted_without_losing_source(self):
  phase=dict(units=['u'],account='原有经过',placement='current',relation_to_previous='unknown',environment=[])
  child=dict(units=['v'],phases=[dict(phase,units=['v'])])
  data=dict(version='r60',scenes=[dict(units=['u'],time_notes=[],phases=[phase,child],world=[])])
  original=deepcopy(data);p=dict(units=[dict(id='u',text='正文一'),dict(id='v',text='正文二')])
  packet,result,audit=restore(p,data)
  self.assertEqual(original,data);self.assertEqual(2,len(result['scenes']))
  self.assertFalse(any(a['kind']=='unassigned_source_preserved_not_model_scene' for a in audit))
 def test_publication_note_retained_and_unknown_not_invented(self):
  packet=dict(units=[dict(id='u',text='真实正文'),dict(id='p',text='PS：求推荐票~')])
  p,r,a=restore(packet,dict(version='r60',scenes=[],world=[]))
  self.assertEqual(['u'],r['scenes'][0]['units']);self.assertEqual('unknown',r['scenes'][0]['phases'][0]['placement'])
  self.assertEqual('PS：求推荐票~',a[0]['units'][0]['text'])
