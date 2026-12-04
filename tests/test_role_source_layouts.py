from tide_narrative.role_source_wire import accept, normalize_reference_lines, role_meaning_view
from test_role_source_wire import archive


def test_listed_references_and_cognition_are_equivalent_to_flat_fields():
    local=archive('甲告知乙。乙答应。')
    flat='角色：乙\n【材料】\n作用：听到甲告知\n选取：甲告知乙。\n选取：乙答应。\n称呼：甲｜当时\n知道：甲\n不知道：无\n称呼：乙｜当时\n知道：乙\n不知道：无'
    listed='角色：乙\n【材料】\n作用：听到甲告知\n选取：\n- “甲告知乙。”\n* “乙答应。”\n称呼：\n- 甲｜当时\n  知道：甲\n  不知道：无\n乙｜当时\n知道：乙\n不知道：无'
    a,b=accept(local,flat),accept(local,listed)
    assert not a['held'] and not b['held']
    ea=a['interactions'][0]['roles'][0]['entries'][0]
    eb=b['interactions'][0]['roles'][0]['entries'][0]
    assert ea['actions']==eb['actions']
    assert [s['source_refs'] for s in ea['selections']]==[s['source_refs'] for s in eb['selections']]
    assert [(k['target_surface'],k['known'],k['unknown']) for k in ea['name_knowledge']]==[(k['target_surface'],k['known'],k['unknown']) for k in eb['name_knowledge']]


def test_multiline_action_stays_with_role_and_stops_at_fields():
    raw='角色：甲\n【材料】\n作用：甲听到了消息。\n\n随后他回答乙。\n选取：甲告知乙。\n角色：乙\n【材料】\n作用：乙听到了。\n选取：甲告知乙。'
    result=accept(archive('甲告知乙。'),raw)
    assert not result['held']
    assert role_meaning_view(result,'a')['entries'][0]['content']=='甲听到了消息。\n随后他回答乙。'
    assert role_meaning_view(result,'b')['entries'][0]['content']=='乙听到了。'
    assert result['raw_output']==raw


def test_cognition_section_does_not_cross_material_boundary():
    raw='角色：甲\n【材料】\n作用：告知\n选取：甲告知乙。\n称呼：\n乙｜当时\n知道：乙\n不知道：无\n【材料】\n作用：再告知\n选取：甲告知乙。\n知道：甲'
    result=accept(archive('甲告知乙。'),raw)
    assert any(x['reason']=='name_list_without_scope' for x in result['held'])


def test_unknown_field_is_not_hidden_as_multiline_action():
    lines,_=normalize_reference_lines('作用：听到消息\n新字段：未定义\n角色：乙\n乙｜当时')
    assert lines[1]=='新字段：未定义'
    assert lines[-1]=='乙｜当时'


def test_bare_material_body_and_headers_preserve_content():
    raw='【交互一】问答\n角色：乙\n【材料】\n乙听见甲告知。\n选取\n甲告知乙。\n称呼\n对象：甲｜当时\n知道：甲\n不知道：无'
    result=accept(archive('甲告知乙。'),raw)
    assert not result['held']
    entry=role_meaning_view(result,'b')['entries'][0]
    assert entry['content']=='乙听见甲告知。'
    assert entry['name_knowledge'][0]['target_surface']=='甲'


def test_inline_system_boundary_never_leaks_to_previous_role():
    for header in ('【系统补充】主体：world','系统补充：主体：world','系统补充\n主体：world'):
        raw='角色：乙\n【材料】\n作用：乙听见。\n选取：甲告知乙。\n'+header+'\n作用：秘密。\n选取：秘密。'
        result=accept(archive('甲告知乙。秘密。'),raw)
        assert not result['held']
        assert role_meaning_view(result,'b')['entries'][0]['content']=='乙听见。'
        assert any(r['system_only'] and r['surface']=='world' for g in result['interactions'] for r in g['roles'])


def test_inline_cognition_and_missing_target_are_not_inferred():
    raw='角色：乙\n【材料】\n作用：听见。\n选取：甲告知乙。\n称呼组：\n- 对象：甲｜当时；知道：甲；不知道：无。\n所指对象｜认识时段\n知道：甲\n不知道：无'
    result=accept(archive('甲告知乙。'),raw)
    groups=role_meaning_view(result,'b')['entries'][0]['name_knowledge']
    assert groups[0]['target_surface']=='甲' and groups[0]['unknown']==[]
    assert groups[1]['target']['entities']==[]
    assert groups[1]['status']=='unresolved_scope'
    assert groups[0]['line']==6
    assert result['raw_output']==raw


def test_three_column_cognition_dash_groups_and_multiple_quotes():
    raw='角色：乙\n【材料】\n作用：乙听见并答应。\n选取：“甲告知乙。”；“乙答应。”\n称呼：\n所指对象｜甲｜认识时段：当时\n知道：甲\n不知道：无\n称呼：乙｜当时——知道：乙；不知道：无。'
    result=accept(archive('甲告知乙。乙答应。'),raw)
    assert not result['held']
    entry=result['interactions'][0]['roles'][0]['entries'][0]
    assert len(entry['selections'])==2
    assert [(n['target_surface'],n['temporal_scope'],n['known'],n['unknown']) for n in entry['name_knowledge']]==[
        ('甲','当时',['甲'],[]),('乙','当时',['乙'],[])]


def test_misplaced_target_value_is_preserved_without_guessing():
    raw='角色：乙\n【材料】\n作用：听见。\n选取：甲告知乙。\n称呼：所指对象｜认识时段：甲\n知道：甲\n不知道：无'
    result=accept(archive('甲告知乙。'),raw)
    group=role_meaning_view(result,'b')['entries'][0]['name_knowledge'][0]
    assert group['target']['entities']==[]
    assert group['raw_scope']=='所指对象｜认识时段：甲'
    assert group['status']=='unresolved_scope'
