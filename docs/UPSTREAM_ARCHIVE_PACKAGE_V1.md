# 上游归档交付包 v1

实现：`tide_narrative.material_package`。语义依据为统一 R74 合同 2026-12-04“上游独立交付包与六七包边界”。此处描述本地文件接口，不定义六七包量测、状态或记忆消费协议。

旧 `role_source_index.export` 及 `role-source-linked-materials-v1` 保留。新入口 `build(index, versions)` 输出 `role-source-archive-package-v1`，保存为 JSON 后无需原数据库即可按明确端点读取。

| 字段 | 用途 |
| --- | --- |
| versions | 请求导出的明确版本，不代表已证实的时间先后 |
| linked_materials | 原导出，保留角色材料组、关系、位置条件和未决判断 |
| archives | 按版本保存清洗档案、原文档案、已有来源映射和系统背景 |
| endpoints | 按版本/层级/本地标识定位内容与已有来源依据 |
| confirmed_receipts | 第三轮当前复用的有效连接回执；继承阶段顺序仍由原连接的 authority 标明 |
| authority | 系统归档用途，未量测、未提交记忆、不可直接交给 Writer |
| fingerprint | 包内容一致性校验；不是外部可信签名或新的语义证明 |

`read_group(package, version, interaction, role)` 返回一个明确角色组及其作用内容。跨章同名不自动合并；system_only 保留。它不是下游自动投递方法。

`read_material(package, material_ref)` 返回一个明确材料端点、已有证据回指、支持依据及接在此端点的关系。不会自动展开邻居内容，不改变关系类型。未定位的选取/参考原记录保留；已有绑定有缺失则标为 unresolved，不删除角色作用。原文回指按已有映射精度返回，当前清洗材料一般为 source-unit，不承诺逐字对齐。

整个包是本地归档，不是模型输入包。它包含系统材料和其他角色内容，不能整包送给角色或模型。未来六七包的适配器须按其协议选择内容和背景；本次未实现该适配器、消费调度、心理数值或常数反推。

离线复验：`tools/verify_material_package_20261204.py`。使用此前五章审计索引，输出包及独立回执到 `output/upstream-package-20261204`。不调用模型。
