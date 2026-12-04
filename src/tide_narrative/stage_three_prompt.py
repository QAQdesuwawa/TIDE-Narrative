"""Versioned, narrow migration of the existing third-stage instructions."""

def scope_coverage_prompt(previous):
    replacements = {
        'to_id是任务target。': '身份任务to_id是任务target；过程接缝的两端选实际关联材料，至少一端属于target或其selectable_children。',
        'time_connection任务判断目标Scene与较早过程是否after/continues/event_reference': 'time_connection任务判断目标过程与候选是否after/continues/event_reference；候选可能并行或只涉及局部子项',
        'connected找到一个有据对应即可完成，其他已知关系沿确认链复用；': '单一身份对应connected找到一个有据对应即可完成，其他已知关系沿确认链复用；过程接缝则逐边确认并单独说明覆盖；',
        '输出JSON {"calls":[工具],"decisions":{"任务ID":{"status":"connected/rejected/unresolved","from_id":"起点ID","to_id":"target ID","relation":"event_reference/continues/after","reason":"依据及关系含义","evidence_ids":["proof_id"],"reused_edges":["已follow的边ID"]}}}。': '输出JSON含calls和decisions。身份/单候选排除沿用status、from_id、to_id、relation、reason、evidence_ids、reused_edges。过程接缝按下面的connections与coverage示例提交。',
    }
    for old,new in replacements.items():
        if previous.count(old)!=1: raise ValueError('legacy prompt fragment changed: '+old)
        previous=previous.replace(old,new)
    return previous+'''

过程接缝工作流（completion_contract=explicit_scope_coverage）：
1. 理解local_comparisons中的target、候选及已确认约束。navigation仅帮助找材料；child_cards帮助选择局部事件，完整证据用read/expand取得。模型使用本请求提供的局部句柄，本地维护稳定编号和原文绑定。
2. 判断需要连接的是整段过程还是已有子项。局部触发连接所涉及的子项；涉及整段时选Scene。并行过程保持并行，多方汇合可以分别连入共同事件；按原文确定关系与方向。
3. 逐条提出有据连接，已确认的直接复用。每条写自己的两端、关系与proof。系统关系保持第二轮角色实际取得内容及当时称呼原样。
4. 检查本次目标范围是否已处理。coverage=complete且remaining=[]表示该范围的相关来源已比较并有据收尾；partial表示还缺材料/来源/范围判断，remaining写具体缺口；unspecified表示尚未作覆盖判断。一条边成功只说明这条边成立。预算结束可保留缺口，覆盖完整是语义判断。

以下为格式示例，实际句柄全部从当前包选取。假设已有证据说明两个并行地点的触发分别延续到同一次会面：
{"calls":[],"decisions":{"当前接缝句柄":{"connections":[{"from_id":"地点甲触发事件句柄","to_id":"会面事件句柄","relation":"continues","reason":"甲的过程在会面延续","evidence_ids":["甲proof","会面proof"],"reused_edges":[]},{"from_id":"地点乙触发事件句柄","to_id":"会面事件句柄","relation":"continues","reason":"乙的过程在会面延续","evidence_ids":["乙proof","会面proof"],"reused_edges":[]}],"coverage":"complete","remaining":[]}}}
两条边各自连接触发与会面，不产生甲先于乙的关系。若只确认甲、乙尚缺证据，则保留甲这一条，coverage填partial，remaining写乙尚缺的依据；下一次复用甲，只处理乙。若当前目标整体无充分连接依据，可connections=[]并保留具体缺口。
'''

def target_integration_prompt(previous):
    """Keep the previous revision intact; clarify the task object's boundary."""
    old='1. 理解local_comparisons中的target、候选及已确认约束。'
    new='1. 读取task_scope：任务是把target及已有子项接入当前材料，不是验证previous_navigation与target必须相连。候选是查找入口，可换用其他已读或检索到的材料；target可在起点或终点。local_comparisons给出可比较材料及已确认约束。'
    if previous.count(old)!=1:raise ValueError('scope prompt revision mismatch')
    return previous.replace(old,new).replace(
        'coverage=complete且remaining=[]表示该范围的相关来源已比较并有据收尾',
        'coverage=complete且remaining=[]表示target范围在当前可访问证据中的相关接续已处理；排除某个候选只结束该对比较，汇合的已知相关来源分别检查，确认来源直接复用').replace(
        '预算结束可保留缺口，覆盖完整是语义判断。',
        'phase=investigate时可调用工具，calls列表可一次请求多个读取；remaining_investigation_calls是模型调用预算，不是工具项数。预算结束保存待办，覆盖完整是语义判断。')

def explicit_reuse_prompt(previous):
    old='3. 逐条提出有据连接，已确认的直接复用。每条写自己的两端、关系与proof。'
    new='''3. 新连接放connections，每条写自己的两端、关系与proof。已有关系从process_status.related_connections选取，放在当前任务的reused_edges列表，由本地按原端点和原类型复用，省去重新填写原连接及proof。这是明确选择，不是再判断该边；reason说明本次覆盖判断。边内部的reused_edges仍表示该条新边所引用的证据链。
仅复用格式示例：{"calls":[],"decisions":{"当前任务句柄":{"connections":[],"reused_edges":["当前包中已确认边句柄"],"coverage":"complete","remaining":[],"reason":"现有关系覆盖了当前目标的相关接续"}}}。若仍有其他缺口，coverage填partial并在remaining说明；复用event_reference仍只表示关联，时间延续保持原有未定状态。'''
    if previous.count(old)!=1:raise ValueError('reuse prompt revision mismatch')
    return previous.replace(old,new)
