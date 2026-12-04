"""Receiver-scoped protocol; earlier prompt versions remain unchanged."""
from .semantic_prompt_personal_reference import SYSTEM as PREVIOUS_SYSTEM


def build():
    base=PREVIOUS_SYSTEM.split('个人正文的称呼绑定（',1)[0].rstrip()
    base=base.replace('未登记且本次需要的主体用就近称签登记。','未登记且本次需要的主体使用局部主体引用，本地按来源登记。')
    base=base.replace('后文复用称签，本地生成ID。','后文复用主体引用，本地生成ID。')
    base=base.replace('称签定义的实体栏','呈现绑定的所指主体栏')
    base=base.replace('用这些指称的称签写完整正文','在取得正文引用当前接收者的呈现绑定')
    base=base.replace('获取行竖线后直接写该角色实际取得的语义','获取行指定接收者及方式，取得行写该角色实际取得的语义')
    base=base.replace('竖线后的语义才是该关系的交付内容','取得行的语义才是该关系的交付内容')
    base=base.replace('未登记角色可在使用前写“主体：新甲 group｜原文称谓”或individual','需明确声明的未登记角色可在使用前写“主体：新甲 group｜可定位的原文依据”或individual')
    base=base.replace('可直接复用写internal｜同内容，有信息差写个人正文','先固定接收者；取得事实和人物呈现均适用时，取得行写同内容；有差异时写个人正文')
    # Existing examples retain their semantic content; only the acquisition wire changes.
    lines=[]
    for line in base.splitlines():
        if line.startswith('获取：') and '｜' in line:
            header,body=line.split('｜',1);lines.extend([header,'取得：'+body])
        else:lines.append(line)
    base='\n'.join(lines)
    base=base.replace('获取：系统标识 方式｜同内容','获取：系统标识 方式；随后取得：同内容')
    base=base.replace('乙 auditory｜甲隔门请乙稍等。','获取：乙 auditory；随后取得：甲隔门请乙稍等。')
    base=base.replace('称签','呈现绑定')
    # Preserve the established temporal, group and reciprocal semantic rules;
    # old five-column protocol instructions are superseded by the contract.
    keep=[]
    for line in PREVIOUS_SYSTEM.splitlines():
        if line.startswith(('时间化填写顺序：','先定观察者和时点，','双向关系分别走这个分支：','共同事件的个人出口：','可复用的用获取行中的同内容')):
            keep.append(line.replace('获取行中的同内容','取得行中的同内容').replace('称签','呈现绑定'))
    return base+'\n\n'+'\n'.join(keep)+CONTEXT_PROTOCOL

CONTEXT_PROTOCOL = r"""

个人获取上下文（本版唯一获取格式）：
系统主体引用用于事实关联；呈现绑定用于某个接收者在当前时点如何指认其中的人；句柄只是引用一份呈现绑定的短标记。三者用途分别保留。

每次先选接收者，随后选其实际取得的内容及当时指称，再写取得正文。父行只写一次接收者：
获取：接收者系统主体引用 取得方式
呈现：本地短句柄｜所指的系统主体引用｜该接收者当时可用的称呼或描述｜支持此时指认的原文依据
取得：该接收者实际取得的语义正文，其中用{{本地短句柄}}引用选好的呈现
呈现行按需要填写多行。接收者从当前获取行继承，本地生成完整绑定；下一条获取开启下一人的上下文。内容行开启下一份系统内容，获取上下文随之结束。已确认适用的普通名字可以直接用，不为每个词填表。

同一接收者、对象和适用认识保持不变时，后续该接收者的取得可继续引用既有句柄。另一接收者有自己的呈现绑定；可以使用相同短句柄，但其所指、显示和依据各自在该人的上下文确定。新认识用新绑定，旧记忆保留。群体可以作所指对象，呈现可为那两人或人群；重要内容保留而具体成员未明时按原有模糊程度记载。

三个出口都在当前接收者上下文完成：
一、事实范围、说法性质、人物呈现均适用时，取得：同内容。本地复用系统正文。internal、自身实施或听到了整句话，只说明内容来源，人物呈现也要适用。
二、存在取得范围或人物呈现差异时，取得行写该角色的具体内容，人物差异处使用当前接收者的呈现绑定。本地只展开明确引用的部分。
三、身份未接时保留有依据的局部指称和已取得内容；未能建立的关系保留未定。本地记录未判断、未引用或绑定待接，不把缺记录解释成不知道。
原话仍用原话行保留实际说出的字，不在引语里展开呈现；正文用描述和代词时，只要语境所指明确就可使用，不要求补姓名。具体私人思想只送给有据取得者。

完整对照：系统知道顾川与林乔，材料发生时两人互不知名。原文：“女子问男子：要登记吗？男子摇头回答：不了。他心想，不愿留下住址。女子说：登记免费。”
【交互】
内容：林乔问顾川是否登记。
依据：女子问男子：要登记吗？
归属：林乔 conscious,performer
获取：林乔 internal
呈现：来人｜顾川｜对方｜女子问男子：要登记吗？
取得：自己问{{来人}}是否登记。
获取：顾川 auditory
呈现：问话者｜林乔｜询问登记的女子｜女子问男子：要登记吗？
取得：{{问话者}}问自己是否登记。
内容：顾川摇头拒绝登记。
依据：男子摇头回答：不了。
归属：顾川 conscious,performer
获取：顾川 internal
取得：自己向{{问话者}}摇头拒绝登记。
获取：林乔 auditory、visual
取得：{{来人}}摇头拒绝登记。
内容：顾川心想不愿留下住址。
依据：他心想，不愿留下住址。
归属：顾川 mental
获取：顾川 internal
取得：同内容
内容：林乔说登记免费。
依据：女子说：登记免费。
归属：林乔 conscious,performer
获取：林乔 internal
取得：自己告诉{{来人}}登记免费。
获取：顾川 auditory
取得：{{问话者}}说登记免费。
【完成】
这四份系统内容与个人获取保留同一过程，公开拒绝和具体私人理由各自有范围。林乔自己的发问、免费声明也使用她当时的指认；自己做过不使对方系统名成为已知。取得正文中需要称呼的人是所指对象，接收者由父行确定，两者无需重复填写。全次目标材料处理完再写完成，邻近参考只辅助理解。
"""
SYSTEM=build()
