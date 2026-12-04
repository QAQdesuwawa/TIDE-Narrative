"""Current second-stage interface; historical experiment runners stay frozen.

Use build + SYSTEM + accept together. No implicit fallback to role-body parsing.
"""
from .semantic_materials_r74 import build as build_scaffold
from .semantic_prompt_role_source import SYSTEM, PROTOCOL
from .role_source_wire import accept, role_view


TASK = '按第二轮SOP整理本次全部场景的角色材料：先写作用，再选依据，相关称呼与时间就近保留。'


def build_agent_log(archive, config, *, perspective, namespace):
    """Reuse authoritative agent/channel metadata; semantic prompt unchanged."""
    from .agent_log_transport import attach
    wire, local = build(attach(archive, config, perspective=perspective, namespace=namespace))
    # Ordered legacy assembly may replace the registry labels; retain the
    # explicit source-agent identity map for output reception, locally.
    local['model_subject_bindings'].update(local['source_transport']['agents'])
    return wire, local

def build(archive):
    wire, local = build_scaffold(archive)
    local['model_protocol'] = PROTOCOL
    local['personal_delivery_policy'] = 'direct_role_entries'
    local['output_protocol'] = PROTOCOL
    wire['处理状态']['本轮任务'] = TASK
    wire['处理状态']['返回协议'] = PROTOCOL
    configure_scope(wire)
    mount_confirmed_processes(wire, local)
    local['selection_interface_receipt'] = dict(protocol=PROTOCOL,
        reused_first_stage=True, generated_role_prose=False,
        consumer='direct_role_entries', legacy_consumer_compatible=False)
    return wire, local


def configure_scope(wire):
    """Current single-response scope; historical scaffold footers stay archival."""
    wire['处理范围']['待整理'] = '有序场景中的全部场景及其连续材料。先通读完整过程，再按原有粒度整理各场景的重要内容及角色切面。'
    return wire


def mount_confirmed_processes(wire, local):
    """Co-locate established phase metadata without inferring sentence times."""
    receipts = []
    for section in ('有序场景', '仅供理解的前文'):
        for scene in wire.get(section, []):
            navigation = {p['阶段']: p for p in scene.get('阶段导航', [])}
            for account in scene.get('第一轮阶段经过', []):
                label = account['阶段']
                account['已有时间关系'] = dict(navigation.get(label, {}))
                receipts.append(dict(section=section, environment=scene['环境主体'], phase=label,
                    navigation_reused=label in navigation, semantic_inference=False))
    wire['阶段经过用途'] = '第一轮阶段经过是已整理的待承接过程，已有时间关系和原文阶段标记就近对应。第二轮在这些过程内整理人物行为、思想、实际取得与当时称呼；历史过程沿其原时点处理，外层阅读或回忆另按外层时点处理。来源性质继续保留。'
    wire['时间标记用途'] = '已有阶段关系直接沿用。阶段标记定位原文所属过程；局部命题若另有时间差异，用时义补充该差异，未明处保留未明。人物知情另按实际取得判断。'
    wire['处理范围']['理解参考'] = '第一轮阶段经过与有序场景原文共同界定待整理过程；仅供理解的前文仍只作上下文。已有系统事实本地保留，第二轮承接其中有意义的人物切面。'
    local['confirmed_process_handoff_receipt'] = dict(version='confirmed-process-v1', entries=receipts,
        raw_materials_preserved=True, phase_time_not_inherited_by_every_sentence=True)
    return wire


def build_cleaned(archive):
    """Explicit cleaned-input entry; pair with CLEANED_SYSTEM/accept_cleaned."""
    from .cleaned_stage_two import build
    return build(archive)

from .cleaned_stage_two import SYSTEM as CLEANED_SYSTEM, accept as accept_cleaned

from .role_source_wire import role_meaning_view
