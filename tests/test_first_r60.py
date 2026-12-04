import json
from copy import deepcopy
import pytest
from tide_narrative.first_prompt_r60 import SYSTEM
from tide_narrative.scene_progression import accept, archive_result
from tide_narrative.world_materials import WorldStore
from tide_narrative.mounted_materials import build


def fixture():
    data=json.loads(SYSTEM.split('返回：')[-1].split('。\n本地')[0])
    texts=['林岚告诉陈越：“门明早才开。”','叙述交代：门锁制度上周已变更，值班员可提前开门。','陈越听后想到自己今晚还要送药，暂时没有说出来。','灯突然熄灭；两人摸到门边，发现门已经开着。']
    p={'entities':[],'reference':{},'units':[{'id':f'u{i+1}','text':t,'start':i*100} for i,t in enumerate(texts)]}
    return p,data


def test_actual_example_restore_mount(tmp_path):
    p,d=fixture();before=deepcopy(d);r=accept(p,d)
    assert before==d
    assert r['world'][0]['placement']=='past'
    assert r['world'][0]['source_units'][0]['text']==p['units'][1]['text']
    archive=archive_result(p,r)
    assert archive['annotation_packet']['world']==r['world']
    wire,local=build(archive)
    notes=wire['有序场景'][0]['连续材料'][1]['已有参考说明']
    assert any(n.get('材料主体')=='world' for n in notes)
    assert all(n.get('材料主体')!='world' for n in wire['有序场景'][0]['连续材料'][2]['已有参考说明'])
    assert 'world' not in local['model_subject_bindings'].values()
    store=WorldStore(tmp_path/'store.json');store.ingest(r);store.ingest(r)
    restored=WorldStore(tmp_path/'store.json')
    assert restored.data==store.data
    assert len(restored.data['observations'])==1 and not restored.data['segments']
    assert len(restored.pending())==1


def test_version_not_every_event_or_mention(tmp_path):
    p,d=fixture();store=WorldStore(tmp_path/'w.json');r=accept(p,d);store.ingest(r)
    oid=r['world'][0]['id']
    receipt={'id':'confirmed-origin','evidence':[oid]}
    seg=store.confirm('start',oid,receipt)
    assert store.confirm('start',oid,receipt)==seg
    # A later mention supports the same background; no new version.
    p2=deepcopy(p);p2['units'][1]['text']='后来又提到上周的门锁制度。'
    d2=deepcopy(d);d2['world'][0]['kind']='state'
    r2=accept(p2,d2);store.ingest(r2);oid2=r2['world'][0]['id']
    store.confirm('support',oid2,{'id':'confirmed-same','evidence':[oid,oid2]},seg)
    for i in range(3):
        store.index_event(seg,{'namespace':r2['source_namespace'],'id':f'event{i}'},{'id':f'index{i}','evidence':[oid2]})
    assert len(store.data['segments'])==1 and len(store.data['event_index'])==3
    with pytest.raises(ValueError,match='change evidence'):store.confirm('change',oid2,{'id':'bad','evidence':[oid2]},seg)
    p3=deepcopy(p);p3['units'][1]['text']='制度再次改变，现在全天开放。'
    d3=deepcopy(d);d3['world'][0].update(content='制度再次改变，现在全天开放。',placement='current',time_context='现在')
    r3=accept(p3,d3);store.ingest(r3);oid3=r3['world'][0]['id']
    new=store.confirm('change',oid3,{'id':'confirmed-change','evidence':[oid,oid3]},seg)
    assert store.data['segments'][new]['previous']==seg
    assert len(store.data['segments'])==2
    assert store.data['segments'][seg]['basis']==oid
    assert not store.pending()
    assert WorldStore(tmp_path/'w.json').data==store.data


def test_invalid_world_source_is_not_guessed():
    p,d=fixture();d['world'][0]['units']=['missing']
    with pytest.raises(ValueError,match='world source'):accept(p,d)


def test_world_only_source_does_not_require_personal_phase():
    p,d=fixture()
    for scene in d['scenes']:
        for phase in scene['phases']:
            phase['units']=[u for u in phase['units'] if u!='u2']
            phase['environment']=[e for e in phase['environment'] if 'u2' not in e['units']]
    r=accept(p,d)
    assert 'u2' in r['scenes'][0]['world_only_units']
    assert r['world'][0]['units']==['u2']
    d['world']=[]
    with pytest.raises(ValueError,match='phase coverage'):accept(p,d)
