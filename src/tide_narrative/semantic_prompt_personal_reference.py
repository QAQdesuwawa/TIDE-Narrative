"""Versioned wire adaptation; R74 prompt remains available unchanged."""
import re
from .semantic_prompt_r74 import SYSTEM as LEGACY_SYSTEM


WIRE_REPLACEMENTS = (('本地会把这份正文原样装给该角色', '本地展开获取正文显式引用的称签，并将展开后的正文装给该角色'),
 ('按你写出的正文交付', '按你选定的取得范围和显式称签展开结果交付'),
 ('本地直接使用这份取得正文', '本地使用这份取得正文及其显式称签展开结果'),
 ('本地采用这份正文，保留系统事实', '本地采用这份正文及其显式称签展开结果，保留系统事实'),
 ('这一行只为当前内容中该取得者的正文绑定人物指称',
  '称签定义固定接收者、所指实体和当时呈现；当前获取正文显式引用它时，本地为该份正文生成绑定。同一接收者、对象和认识适用范围不变，后续获取可引用同一定义'),
 ('多个需要绑定的指称各写一行', '每个新指称定义一行，已有适用定义直接引用'),
 ('用选定的局部指称组织个人正文，先定义其系统对应', '先定义选定指称的系统对应，再在个人正文中引用该称签'),
 ('用这些指称写个人正文，在个人正文相应位置引用已定义的称签', '定义选定指称，在个人正文相应位置引用该称签'),
 ('用这些指称写完整正文，最后标明取得方式', '用这些指称的称签写完整正文，最后标明取得方式'),
 ('沿用原流程与四列称呼格式', '沿用原语义流程与五列称签格式'),
 ('获取正文为“蒙面女子问乙找谁”，称呼为“乙｜甲｜蒙面女子｜原文中蒙面女子的描写”',
  '先定义“称签：蒙面来人｜乙｜甲｜蒙面女子｜原文中蒙面女子的描写”，获取正文为“{{蒙面来人}}问乙找谁”'),
 ('在提问时，男子取得的内容可写“蒙面女子问自己找谁”；称呼对应为“许宁｜林乔｜蒙面女子｜蒙面女子问对面的陌生男子”。',
  '在提问时，先定义“称签：提问女子｜许宁｜林乔｜蒙面女子｜蒙面女子问对面的陌生男子”；男子取得正文写“{{提问女子}}问自己找谁”。'),
 ('在回答后，女子取得的内容可写“对面的陌生男子自称许宁，说来找店主”；称呼对应为“林乔｜许宁｜许宁｜我叫许宁”。',
  '在回答后，先定义“称签：回答男子｜林乔｜许宁｜许宁｜我叫许宁”；女子取得正文写“对面的陌生男子自称{{回答男子}}，说来找店主”。'),
 ('实际仍使用原来的内容、依据、归属、获取和称呼行', '实际使用内容、依据、归属、称签和获取行'),
 ('“称呼：丙｜甲、乙｜那两个人｜支持这两个人的原文”', '“称签：同行者｜丙｜甲、乙｜那两个人｜支持这两个人的原文”，丙的获取正文显式引用{{同行者}}'))


def adapt(original):
    lines=original.splitlines();out=[];counter=0;definitions={}
    for line in lines:
        if line.startswith('称呼：'):
            parts=line[3:].split('｜',3)
            if len(parts)==4:
                observer,target,label,source=parts
                if '系统实体' in target or '系统实体' in observer:
                    out.append('称签：局部句柄｜接收角色系统标识｜所指系统实体｜当时呈现文字｜原文依据');continue
                # Convert the existing complete examples, keeping their semantic
                # judgments and evidence. Generated bindings are now local.
                index=next((i for i in range(len(out)-1,-1,-1)
                    if out[i].startswith('获取：'+observer+' ') and '｜' in out[i]
                    and label in out[i].split('｜',1)[1]),None)
                if index is not None:
                    key=(observer,target,label,source)
                    fresh=key not in definitions
                    if fresh:
                        counter+=1;definitions[key]='示例称签'+str(counter)
                    handle=definitions[key]
                    left,body=out[index].split('｜',1)
                    out[index]=left+'｜'+body.replace(label,'{{'+handle+'}}')
                    if fresh:
                        out.insert(index,f'称签：{handle}｜{observer}｜{target}｜{label}｜{source}')
                    continue
        out.append(line)
    text='\n'.join(out)
    # Replace transport descriptions, retaining semantic and timing obligations.
    text=text.replace('随后就近记录其系统对应','先定义其系统对应')
    text=text.replace('再就近记录其系统对应','先定义其系统对应')
    text=text.replace('最后绑定正文里实际使用的指称','在个人正文相应位置引用已定义的称签')
    text=text.replace('正文使用当时称呼后再填绑定','称签定义一次，个人正文用显式标记引用，本地同时生成呈现和绑定')
    text=text.replace('称呼行的第二项回答“第三项这个词指的是谁”，不是回答“这句话对谁说”','称签依次说明句柄、接收者、所指实体、呈现文字、依据；所指实体是呈现文字指向的人')
    text=text.replace('称呼绑定的实体栏','称签定义的实体栏')
    for old,new in WIRE_REPLACEMENTS:
        if old not in text:
            raise ValueError(f"Prompt migration anchor missing: {old}")
        text=text.replace(old,new)
    return text


SYSTEM=adapt(LEGACY_SYSTEM)
SYSTEM+='''

本版个人指称接口（替代原来独立填写“称呼”行的输出方式，语义与时间职责沿用）：
称签：来客｜女子｜周明瑞｜先生｜“先生，你是今天第一位来占卜的人，免费。”
获取：女子 auditory｜{{来客}}摇头拒绝占卜。
这里“来客”是本次自由取的短句柄，不是永久ID。模型判断该接收者在该时点适合什么指称；本地把{{来客}}展开为先生，并从同一定义生成身份绑定。这样实际正文与绑定只有一个称呼来源。需要引用时先定义，随后明确使用标记；同一接收者、对象和认识适用范围不变，可在后续获取中继续使用该标记。新的认识定义新句柄，在后续适用内容中选用；旧定义与旧正文保留。
系统内容、归属、对象继续用系统称签；个人取得正文遇到匿名、化名或与系统名不同的称呼，用{{句柄}}落位。对不同接收者分别定义。有据沿用系统名的普通内容、没有人物称呼的内容照旧书写。获取范围仍由模型确定；这个接口只减少已选称呼在正文和绑定里的重复填写。
称签只在获取正文的叙述位置展开。直接引语保持原话，原话/依据行仍用原文定位。引用称签表示模型确认它适用于此人的此段取得；本地只执行，不猜知情、时点或主体。定义可以跨多个交互复用，但不会自动套到未引用的正文。

完整示例：原文“顾川把钥匙递给妹妹。妹妹一直叫他阿青。妹妹接过说：谢谢，阿青。”
【交互】
内容：顾川把钥匙递给妹妹。
依据：顾川把钥匙递给妹妹。
归属：顾川 conscious,performer
获取：顾川 internal｜同内容
称签：哥哥称呼｜妹妹｜顾川｜阿青｜妹妹一直叫他阿青。
获取：妹妹 visual｜{{哥哥称呼}}把钥匙递给自己。
内容：妹妹接过钥匙并感谢顾川。
依据：妹妹接过说：谢谢，阿青。
归属：妹妹 conscious,performer
获取：妹妹 internal｜自己接过钥匙并感谢{{哥哥称呼}}。
获取：顾川 auditory｜妹妹感谢自己。
【完成】
原有示例中的事实范围和角色差异继续有效；本版只将称呼判断收束为称签定义和就近引用，本地生成旧式绑定关系。全章仍一次处理到末尾，无新增核对模型。
'''
