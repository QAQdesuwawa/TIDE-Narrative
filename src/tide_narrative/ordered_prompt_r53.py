"""R53: core-bound acquisition and auxiliary context; historical prompts retained."""
from .ordered_prompt_r52 import SYSTEM as PREVIOUS_SYSTEM, EXAMPLE_BLOCKS, EXAMPLE_OUTPUT as PREVIOUS_OUTPUT

def core_example(text):
    lines=[];current=None
    for line in text.splitlines():
        if line.startswith('【'):current=None
        if line.startswith('核心：'):current=line.partition('：')[2]
        if line.startswith(('归属：','获取：')):
            left,sep,scope=line.partition('｜')
            if scope!=current:
                lines.append('核心：'+scope);current=scope
            line=left+'｜本核心'
        lines.append(line)
    return '\n'.join(lines)
EXAMPLE_OUTPUT=core_example(PREVIOUS_OUTPUT)
SYSTEM=PREVIOUS_SYSTEM.replace(PREVIOUS_OUTPUT,EXAMPLE_OUTPUT)
start=SYSTEM.index('3. 找到核心')
end=SYSTEM.index('5. 重要内容',start)
SYSTEM=SYSTEM[:start]+"""3. 明确核心和主体：保住重要言行、提议回应、具体思想、条件结果及重要背景。核心可以是公开信息、具体隐秘计划或未知，不因为重要就自动公开。按上下文判断信息分量，不用字数、单个词或标签数量决定。否定与关键条件随核心完整保留。
4. 针对核心判断哪些角色实际取得及其途径，写好一次核心范围后，关系就近引用本核心。本地直接复用范围，不用为每个角色再抄一次。角色之间有重要取得差异时，分为必要的核心，保留同一交互联系。随后将方式、程度、轻微神态、模糊感受、补充顾虑挂到同句对应核心；附属只帮助理解，挂好即可完成，不逐项填写受众或心理标签。具体秘密和影响决定的内容属于独立核心，不是低信息量附属。普通修饰可以自然保留在核心表达里；需要单独存放的补充才写附属。无具体内容的思索随表现保留，不补想法。
"""+SYSTEM[end:]
SYSTEM=SYSTEM.replace('重要内容有原主体、取得范围适用、其余有系统保存位置','核心有原主体、核心取得关系适用、附属有合理挂靠、其余有系统保存位置')
SYSTEM=SYSTEM.replace('定位找到块，关系行另选范围。','定位找到块，核心行选择原文范围，角色关系引用当前核心。')
SYSTEM=SYSTEM.replace('归属：主体称呼 标签｜范围首尾\n获取：角色称呼 方式｜实际取得范围首尾','核心：范围首尾\n归属：主体称呼 标签｜本核心\n获取：角色称呼 方式｜本核心')
SYSTEM=SYSTEM.replace('每行选一个块内连续范围','每个核心选一个块内连续范围')
SYSTEM=SYSTEM.replace('同人不同范围、多人同范围分别写行','多人取得同一核心分别写关系行；另一个核心先写核心行，再写它的关系')
SYSTEM=SYSTEM.replace('需要明确核心与补充的联系时，在当前材料内就近写：','每个需要角色关系的内容先写核心，关系行固定写本核心；需要辅助说明时接附属：')
SYSTEM=SYSTEM.replace('这些是系统组织记录，没有自动角色交付。明确取得仍用关系行，附属不用再裁心理子类；普通修饰可留在核心范围，无需逐词写附属。需要独立意义或不同交付时才分选区。','核心没有默认听众，角色关系由你判断。关系行只指当前核心；新核心切换引用对象，新材料清空。附属以辅助说明保存，不生成独立取得事实，不再逐项判断谁看见，不裁心理子类。重要隐秘独立成核心。')
SYSTEM=SYSTEM.replace('角色取得关系引用其中实际获得的范围','核心下挂主体与角色取得关系、低信息量附属；附属挂好即止步')
SYSTEM=SYSTEM.replace('也不自动交给看见动作的人','作为辅助说明保留，不生成“看见了顾虑”的获取事实')
SYSTEM=SYSTEM.replace('人物实际获得的内容','人物实际获得的核心内容')
SYSTEM=SYSTEM.replace('又能分别取出每人实际获得的内容','又能分别取出每人实际获得的核心及单列的辅助说明')
