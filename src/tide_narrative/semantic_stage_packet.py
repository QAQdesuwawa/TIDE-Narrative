"""Mount existing first-stage accounts without conferring character knowledge."""
from copy import deepcopy


def mount_stage_accounts(wire, archive):
    bindings = archive.get('model_subject_bindings', {})
    scenes = {s['id'] + ':environment': s for s in archive.get('scenes', [])}
    receipts = []
    time_receipts = []
    for section in ('有序场景', '仅供理解的前文'):
        for scene in wire.get(section, []):
            source = scenes.get(bindings.get(scene['环境主体']))
            if source is None:
                raise ValueError('stage account has no established scene binding')
            for index, material in enumerate(scene['连续材料']):
                for note in material.get('已有参考说明', []):
                    if note.get('类型') != '时间' or '阶段' not in note:
                        continue
                    # This is a phase membership mark, not a timestamp for
                    # every proposition in the source. Keep navigation intact.
                    if any(key in note for key in ('位置', '与前阶段关系', '参照阶段')):
                        original = deepcopy(note)
                        for key in ('位置', '与前阶段关系', '参照阶段'):
                            note.pop(key, None)
                        time_receipts.append(dict(section=section, scene=source['id'],
                            material_index=index, original=original, sent=deepcopy(note)))
            labels = {note['阶段'] for material in scene['连续材料']
                      for note in material.get('已有参考说明', []) if note.get('类型') == '时间' and '阶段' in note}
            accounts = []
            for i, phase in enumerate(source['phases'], 1):
                label = '阶段' + str(i)
                if label not in labels:
                    continue
                if not phase.get('account'):
                    continue
                accounts.append(dict(阶段=label, 已整理经过=phase['account']))
                receipts.append(dict(section=section, scene=source['id'], phase=phase['id'],
                    source_units=deepcopy(phase['units']), account=phase['account'], authority='first_stage_system_reference'))
            scene['第一轮阶段经过'] = accounts
    wire['阶段经过用途'] = '第一轮已整理经过用于理解系统过程和衔接；原文用于核对。它是系统参考，角色实际知道什么仍按当时的取得判断。'
    wire['时间标记用途'] = '阶段导航保留阶段进展的先后；连续材料上的时间标记表示阶段归属。同一阶段可以包含当前动作、先前事件的补述、回忆和未来计划，各件事按原文的实际时间理解，需要时用时义保留差异或未明。'
    wire['处理范围'] = dict(
        待整理='有序场景中的全部场景及其连续材料。先通读完整过程，再按原有粒度整理各场景的重要内容及角色切面；全部目标处理完，最后写一次【完成】。',
        理解参考='仅供理解的前文及第一轮阶段经过用于辨明上下文。参考身份不取消待整理材料中的任务；只在参考中出现的过程作为理解依据。')
    archive['stage_account_packet_receipt'] = dict(version='phase-account-v2', entries=receipts,
        target_section='有序场景',reference_section='仅供理解的前文')
    if time_receipts or 'phase_time_packet_receipt' not in archive:
        archive['phase_time_packet_receipt'] = dict(version='phase-membership-v1',
            entries=time_receipts, original_phases_preserved=True, navigation_preserved=True)
    return wire
