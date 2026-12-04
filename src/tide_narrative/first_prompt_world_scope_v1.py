"""Current first-stage prompt; historical R61 and frozen runners stay intact."""
from .first_prompt_r61 import SYSTEM as PREVIOUS_SYSTEM

REVISION = 'world-scope-20261203'
OLD = '持续性和旁白来源本身不决定world归属。'
NEW = ('判断world的尺度：它是当前人物行动所面对、在这几人的任务和现场之外仍成立的背景条件，'
       '其变化超出当前人物调整任务、交换物品或操作现场物件的范围。'
       '个人目标、秘密意图、协作分工和当前任务要求随人物阶段保留；'
       '当前行动能改变的现场物件、库存与局部条件随事件和environment保留。'
       'world保存通用规则本身，本次使用规则的行动、资源状态和成败各归当前过程。'
       '持续性和旁白来源本身不决定world归属。')
OLD_CHANGE = '人物推动了制度或地理等世界背景的变化时，人物行为随阶段保留，world记录背景本身的变化。'
NEW_CHANGE = ('先确认变化对象属于上述背景尺度，再处理人物推动的世界变化：'
              '人物行为随阶段保留，world记录制度、地理格局等背景本身的变化。')
assert PREVIOUS_SYSTEM.count(OLD) == PREVIOUS_SYSTEM.count(OLD_CHANGE) == 1
SYSTEM = PREVIOUS_SYSTEM.replace(OLD, NEW).replace(OLD_CHANGE, NEW_CHANGE)
