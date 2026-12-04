"""R57 first-stage workflow; prior prompt remains importable."""
from .first_prompt_pre_r57 import SYSTEM as PREVIOUS_SYSTEM
SYSTEM=PREVIOUS_SYSTEM.replace('entities是已确认系统人物索引','entities是供复用的系统人物索引，沿用其既有确认状态')
SYSTEM=SYSTEM.replace('account用保义叙述留下重要提议、回应、决定、思想和变化。','阶段account用保义叙述留下重要提议、回应、决定、思想和变化；场景account是简要导航，详细经过在阶段中承载，持续说明放background。完整原文由本地保存。')
SYSTEM=SYSTEM.replace('"account":"完整场景保义叙述"','"account":"场景主线导航"')
SYSTEM=SYSTEM.replace('"text":["原文连续引文"]','"units":["时间依据原文ID"]')
SYSTEM += """
执行顺序与字段用途：
1. 先通读章内上下文，按仍在继续的交互、独立活动与重要变化组织场景和阶段。换说话者、短暂心理活动或插入背景可以留在同一阶段；关键转折保留先后。
2. 写阶段经过时，保留原文的信息来源：人物说了什么、想或猜测什么、叙述交代了什么。场景导航和阶段经过沿用同一来源理解。人物有策略地表达与说法真假是两件事，真假限定随原文依据保留；没有充分说明时以“某人说/猜测……”保存。叙述插入的制度背景写成背景说明，角色实际介绍它时才写为角色发言。
3. 将当前环境或物件状况挂为state，明确变化挂为change；人物活动在阶段经过中保留，环境子项着重承载相关状态结果。历史、制度、能力规则等持续背景放background，保留介绍或推测的语境；挂靠场景是来源位置，不代表该规则只在这个场景有效，也不代表在场者全知道。
4. 标时间：现在说、想或回忆是一层，其中指向的过去、未来或假设是另一层，在时间说明中讲清所指。hypothetical表示假设情境，真假沿叙述语境表达。第二轮负责谁实际获得哪些内容，第一轮提供可用支架。
5. 完成标准：原文单元均有场景与阶段位置，重要交互、条件结果、背景及变化保住，来源和时间一致。轻微修饰随经过保留即可。

时间依据的返回方式：整段直接用units，原文本地补回；需要段内选区时，将该条units替换为refs:[{"unit":"已有原文ID","quote":"原文开头…原文结尾"}]。例如原文u2为“她说：去年冬天学院调整了入学要求。”，引用可写{"unit":"u2","quote":"去年冬…学要求"}。首尾可适当延长以唯一定位，短内容可原样引用。每条refs有自己的原文单元，跨段引用分开列。本地恢复完整连续范围、编号与偏移，模型负责语义选择和说明。旧text原文引用仍可接受。

完整小例：u1“林岚说：学院只招成年人。”；u2“学院去年已经取消了年龄限制。”；u3“忽然灯灭了，两人摸索着离开。”。
返回：{"scenes":[{"units":["u1","u2","u3"],"account":"林岚谈到招生规定，随后停电，两人离开。","background":[{"units":["u2"],"content":"叙述交代学院去年已经取消年龄限制。"}],"time_notes":[{"units":["u2"],"account":"制度变更发生在去年，早于当前谈话。","placement":"past","relation_to_scene":"before"}],"phases":[{"units":["u1","u2"],"account":"林岚说学院只招成年人，叙述在这里补充去年已变更的制度。","placement":"current","relation_to_previous":"unknown","environment":[]},{"units":["u3"],"account":"灯突然灭了，两人随后摸索离开。","placement":"current","relation_to_previous":"after","environment":[{"units":["u3"],"kind":"change","content":"灯突然熄灭。"}]}]}]}。
这里保留林岚的说法与叙述背景各自身份；制度变更所指时间是过去，插入背景并未使当前谈话回到去年。听众是否知道新规由第二轮判断。
"""
