"""Current first-stage prompt; previous scope revision retained separately."""
from .first_prompt_world_scope_v1 import SYSTEM as PREVIOUS_SYSTEM
REVISION = 'world-statement-scope-20261203'
OLD = '判断world的尺度：它是当前人物行动所面对、在这几人的任务和现场之外仍成立的背景条件，其变化超出当前人物调整任务、交换物品或操作现场物件的范围。'
NEW = '先判断原文陈述的对象及适用范围，再挂载：environment保存某个现场、某段过程的具体状态；world保存跨当前现场成立的背景格局、制度、知识或规则。人物能否改变它只作辅助判断；当前视图中的自然条件仍按局部环境保留。短例：“眼前正是白天”是现场状态；“这个世界的白昼持续三个月”是世界规则。范围未明确的内容沿原有语境保留，后续有依据再关联。'
OLD_SHARE = '阶段、environment、world可共享来源；'
NEW_SHARE = '同一原文中的内容分别满足阶段、environment、world的挂载条件后，可共享来源；同一句兼含现场状态和背景规则时，各自保留其适用范围；'
assert PREVIOUS_SYSTEM.count(OLD) == PREVIOUS_SYSTEM.count(OLD_SHARE) == 1
SYSTEM = PREVIOUS_SYSTEM.replace(OLD, NEW).replace(OLD_SHARE, NEW_SHARE)
