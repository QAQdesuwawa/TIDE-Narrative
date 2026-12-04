import json
import re
import unittest
from pathlib import Path
from copy import deepcopy

from tide_narrative.role_source_wire import accept, role_view
from tide_narrative.semantic_prompt_role_source import SYSTEM, PROTOCOL


HISTORICAL_SYSTEM = (Path(__file__).parent/'fixtures/role_source_pre_no_examples.txt').read_text(encoding='utf-8')

def archive(source):
    return dict(model_protocol=PROTOCOL, units=[dict(id='u1', text=source)], scenes=[],
                entities=[dict(id='a', names=['甲']), dict(id='b', names=['乙'])],
                model_subject_bindings={'甲':'a', '乙':'b'})


class RoleSourceTests(unittest.TestCase):
    def test_multiline_speaker_quote_typography_restores_original(self):
        source = 'Jack: I will help.\nJane: I will find "wood".'
        out = accept(archive(source), '【交互】\n角色：甲\n【材料】\n作用：听到两人的发言\n选取：Jack: I will help.\nJane: I will find “wood”.')
        self.assertEqual(out['held'], [])
        selections = out['interactions'][0]['roles'][0]['entries'][0]['selections']
        self.assertEqual(len(selections), 2)
        ref = selections[1]['source_refs'][0]
        self.assertEqual(source[ref['start']:ref['end']], 'Jane: I will find "wood".')

    def test_direct_own_speech_and_received_reply_without_acquisition_rows(self):
        a = archive('甲说请走。乙答好的。')
        original = deepcopy(a)
        raw = '''【交互】
角色：甲
【材料】
选取：甲说请走。乙答好的。
作用：要求乙离开，听到乙回应
角色：乙
【材料】
选取：甲说请走。乙答好的。
作用：听到甲要求并作答
【完成】'''
        out = accept(a, raw)
        self.assertEqual(out['held'], [])
        self.assertTrue(out['completed'])
        self.assertEqual(len(out['interactions'][0]['roles']), 2)
        self.assertEqual(len(role_view(out,'a')['groups'][0]['entries']), 1)
        self.assertEqual(len(role_view(out,'b')['groups'][0]['entries']), 1)
        self.assertEqual(a, original)
        self.assertEqual(out, accept(a, raw))
        self.assertEqual(out['receipt']['reconstructed_time_edges'],0)

    def test_distinct_role_scope_with_disjoint_public_selection(self):
        out = accept(archive('甲说请走。甲心想藏起信。乙答好的。'), '''【交互】
角色：甲
【材料】
选取：甲说请走。甲心想藏起信。乙答好的。
作用：要求乙离开，想到藏信，听到回应
角色：乙
【材料】
选取：甲说请走。
选取：乙答好的。
作用：听到要求并回应
【完成】''')
        self.assertEqual(out['held'], [])
        source = out['archive']['units'][0]['text']
        refs = role_view(out,'b')['groups'][0]['entries'][0]['source_ranges']
        self.assertEqual(''.join(source[r['start']:r['end']] for r in refs),'甲说请走。乙答好的。')

    def test_system_subject_is_not_self_knowledge(self):
        out = accept(archive('甲没有注意到乙。'), '''【交互】
系统补充：甲
【材料】
选取：甲没有注意到乙。
作用：未注意乙的状态
【完成】''')
        self.assertEqual(out['held'], [])
        self.assertEqual(role_view(out,'a')['groups'], [])

    def test_existing_phase_and_time_notes_not_resorted(self):
        a = archive('甲今天想起昨日见过乙。')
        a['scenes']=[dict(id='s1',units=['u1'],phases=[dict(id='p1',units=['u1'],placement='current',previous=None,relation_to_previous='unknown')])]
        out = accept(a, '''角色：甲
【材料】
选取：甲今天想起昨日见过乙。
作用：想起过去见面
时义：今天想起，见面发生在昨日。
【完成】''')
        e=out['interactions'][0]['roles'][0]['entries'][0]
        self.assertEqual(e['temporal_notes'],['今天想起，见面发生在昨日。'])
        self.assertEqual(e['phase_references'][0]['phase'],'p1')
        self.assertEqual(e['phase_references'][0]['relation_to_previous'],'unknown')
        self.assertEqual(role_view(out,'a')['reconstructed_time_edges'],0)

    def test_name_cognition_stays_in_current_role_and_out_of_plain_view(self):
        out=accept(archive('甲只知道乙叫阿山。甲向乙问好。'), '''角色：甲
【材料】
选取：甲向乙问好。
作用：向对方问好
称呼：乙｜问好时
知道：阿山
不知道：乙
参考：甲只知道乙叫阿山。
【完成】''')
        self.assertEqual(out['held'],[])
        r=out['interactions'][0]['roles'][0]
        k=r['entries'][0]['name_knowledge'][0]
        self.assertEqual(k['observer'],r['id'])
        self.assertEqual(k['known'],['阿山'])
        self.assertEqual(k['unknown'],['乙'])
        self.assertNotIn('阿山',json.dumps(role_view(out,'a'),ensure_ascii=False))
        self.assertNotIn('乙',json.dumps(role_view(out,'a'),ensure_ascii=False))

    def test_section_footer_and_same_role_reuse(self):
        out=accept(archive('甲点头。甲离开。'), '''【交互】
角色：甲
【材料】
选取：甲点头。
作用：点头
【完成】此处整理好
角色：甲
【材料】
选取：甲离开。
作用：离开
【完成】结束''')
        self.assertTrue(out['completed'])
        self.assertEqual(out['held'],[])
        self.assertEqual(len(out['interactions'][0]['roles']),1)
        self.assertEqual(len(role_view(out,'a')['groups'][0]['entries']),2)

    def test_multiline_selection_and_reference_keep_role_and_system_scope(self):
        a=archive('甲说请走。乙答好的。甲担心迟到。')
        out=accept(a,'【交互】门口交谈\n角色：乙\n【材料】\n作用：听到要求并答应\n选取：\n甲说请走。\n乙答好的。\n参考：\n甲担心迟到。\n系统补充：甲\n【材料】\n作用：担心迟到\n选取：甲担心迟到。')
        self.assertEqual(out['held'],[])
        roles=out['interactions'][0]['roles']
        self.assertEqual(len(roles[0]['entries'][0]['selections']),2)
        self.assertEqual(len(roles[0]['entries'][0]['references']),1)
        self.assertTrue(roles[1]['system_only'])
        self.assertNotIn('甲担心迟到',str(roles[0]['entries'][0]['selections']))

    def test_multiline_source_sentence_with_colon_is_source_not_a_field(self):
        out=accept(archive('他喃喃自语道：“等一下。”甲点头。'),'角色：甲\n作用：听到请求并点头\n选取：\n他喃喃自语道：“等一下。”\n甲点头。')
        self.assertEqual(out['held'],[])
        self.assertEqual(len(out['interactions'][0]['roles'][0]['entries'][0]['selections']),2)

    def test_multiline_reference_does_not_swallow_unknown_field(self):
        out=accept(archive('甲点头。'),'角色：甲\n作用：点头\n选取：\n甲点头。\n陌生字段：乙回答\n无依据附文')
        self.assertEqual(len(out['interactions'][0]['roles'][0]['entries'][0]['selections']),1)
        self.assertEqual(sum(x['reason']=='unrecognized_or_empty_line' for x in out['held']),2)

    def test_action_first_and_quote_first_preserve_same_role_material(self):
        a=archive('甲说请走。乙答好的。')
        header='【交互】\n角色：乙\n【材料】\n'
        action='作用：听到甲要求离开并答应'
        quote='选取：甲说请走。乙答好的。'
        left=accept(a,header+action+'\n'+quote)
        right=accept(a,header+quote+'\n'+action)
        self.assertEqual(left['interactions'],right['interactions'])
        self.assertEqual(left['held'],[])
        self.assertFalse(left['semantic_coverage_verified'])

    def test_current_scope_replaces_inherited_footer_without_touching_material(self):
        from tide_narrative.second_stage_current import configure_scope
        packet={'处理范围':{'待整理':'旧说明【完成】','理解参考':'保留参考'},'有序场景':[{'连续材料':['原材料']}]}
        configure_scope(packet)
        self.assertNotIn('【完成】',packet['处理范围']['待整理'])
        self.assertEqual(packet['处理范围']['理解参考'],'保留参考')
        self.assertEqual(packet['有序场景'],[{'连续材料':['原材料']}])

    def test_marker_free_output_preserves_entries_without_claiming_coverage(self):
        body='角色：甲\n选取：甲点头。\n作用：点头'
        a=accept(archive('甲点头。'),body)
        b=accept(archive('甲点头。'),body+'\n【完成】')
        self.assertEqual(a['interactions'],b['interactions'])
        self.assertEqual(a['parse_status'],'parsed')
        self.assertFalse(a['semantic_coverage_verified'])
        self.assertFalse(a['legacy_completion_marker'])
        self.assertTrue(b['legacy_completion_marker'])
        self.assertNotIn('【完成】',SYSTEM)

    def test_old_protocol_or_missing_role_not_silently_delivered(self):
        a=archive('甲点头。')
        a['model_protocol']='source-selection-v1'
        with self.assertRaises(ValueError):accept(a,'【完成】')
        a['model_protocol']=PROTOCOL
        out=accept(a,'选取：甲点头。\n作用：点头\n【完成】')
        self.assertEqual(out['interactions'],[])
        self.assertTrue(out['held'])

    def test_semicolon_separated_referents_restore_without_semantic_guessing(self):
        out=accept(archive('甲对乙说你先走。'), '''角色：甲
【材料】
选取：甲对乙说你先走。
作用：要求乙先走
指代：我｜甲；你｜乙
称呼：乙｜此时
【完成】''')
        entry=out['interactions'][0]['roles'][0]['entries'][0]
        self.assertEqual([(r['expression'],r['target_surface']) for r in entry['referents']], [('我','甲'),('你','乙')])
        self.assertEqual([r['target']['entities'] for r in entry['referents']], [['a'],['b']])
        self.assertEqual(entry['name_knowledge'][0]['status'],'incomplete')
        self.assertIsNone(entry['name_knowledge'][0]['known'])
        self.assertEqual([h['reason'] for h in out['held']],['name_knowledge_incomplete'])

    def test_semicolon_in_target_description_is_not_split_as_extra_referent(self):
        out=accept(archive('甲点头。'), '''角色：甲
选取：甲点头。
作用：点头
指代：他｜那个行人；身份待接
【完成】''')
        refs=out['interactions'][0]['roles'][0]['entries'][0]['referents']
        self.assertEqual(refs[0]['target_surface'],'那个行人；身份待接')

    def test_empty_optional_referent_is_not_a_missing_required_value(self):
        out=accept(archive('甲点头。'), '角色：甲\n选取：甲点头。\n作用：点头\n指代：无。\n【完成】')
        self.assertEqual(out['held'], [])
        self.assertEqual(out['interactions'][0]['roles'][0]['entries'][0]['referents'], [])

    def test_nickname_and_hidden_identity_examples_bind_independent_lists(self):
        examples = re.findall(r'完整对照([一二三四五六七八九])[^\n]*原文：“([^\n]+)”\n(【交互】.*?)(?=\n(?!【|角色：|选取：|作用：|方式：|指代：|称呼：|知道：|不知道：|时义：|参考：|待接：|系统补充：))', HISTORICAL_SYSTEM, re.S)
        by_label = {label:(source,reply) for label,source,reply in examples}
        self.assertIn('九', by_label)
        for label, expected_unknown in [('四',['梁舟']), ('九',[])]:
            source, reply = by_label[label]
            result = accept(archive(source), reply)
            self.assertEqual(result['held'], [])
            shop = next(r for g in result['interactions'] for r in g['roles'] if r['surface']=='店主')
            knowledge = [k for e in shop['entries'] for k in e['name_knowledge']]
            self.assertEqual(len(knowledge), 1)
            self.assertEqual(knowledge[0]['known'], ['阿河'])
            self.assertEqual(knowledge[0]['unknown'], expected_unknown)
            self.assertEqual(knowledge[0]['status'], 'complete')
            self.assertEqual(len(result['interactions'][0]['roles']), 2)

    def test_all_six_role_first_examples_bind(self):
        matches=re.findall(r'完整对照[一二三四五六][^\n]*原文：“([^\n]+)”\n(【交互】.*?)(?=\n(?!【|角色：|选取：|作用：|方式：|指代：|称呼：|知道：|不知道：|时义：|参考：|待接：|系统补充：))',HISTORICAL_SYSTEM,re.S)
        self.assertEqual(len(matches),6)
        for source,reply in matches:
            with self.subTest(source=source):
                out=accept(archive(source),reply)
                self.assertEqual(out['held'],[])
                self.assertFalse(out['semantic_coverage_verified'])
                for g in out['interactions']:
                    for r in g['roles']:
                        self.assertTrue(all(e['status']=='bound' for e in r['entries']))


if __name__=='__main__':unittest.main()
