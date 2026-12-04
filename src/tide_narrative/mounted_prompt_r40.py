"""R40 adds source-bound subject registration; R39 semantics retained."""
from .mounted_prompt_r39 import SYSTEM as PREVIOUS
SYSTEM=PREVIOUS.replace('entities用于身份索引，', 'entities是已确认的身份索引，可在本章发现新的个人或群体，')+"""

主体登记与复用：已有主体用entities中的ID。原文出现索引以外的个人或群体时，在该材料来源后就近登记：
主体：新甲 individual｜原文称谓
主体：新乙 group｜原文群体称谓
后续归属、获取行用新甲或新乙；本地生成永久编号。同一主体登记一次并复用称签，不同主体使用不同称签。群体的想法留给群体，具体某人属于其中哪部分仍按原文理解。登记仅说明是谁，取得内容仍由获取行确定。
例如entities已有a店长，原文u6“店长的助手问：‘明天开门吗？’几个顾客觉得太早。”：
【材料】
来源：u6
主体：新甲 individual｜店长的助手
主体：新乙 group｜几个顾客
归属：新甲 performer｜店长的助手问：‘明天开门吗？’
归属：新乙 thinker｜几个顾客觉得太早
具体听众结合上下文填获取。称签是本次输出的引用工具，长期身份与跨章合并由本地记录及后续衔接处理。
"""
