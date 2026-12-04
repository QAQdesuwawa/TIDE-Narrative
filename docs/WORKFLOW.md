# 当前三轮接口

此发布保存源码模块与离线协议测试，不提供绑定特定云服务的整本小说一键运行脚本。模型、调用预算和原文由使用方提供。用原文制作的packet和每次回包应在本地留档，发布范围见PUBLICATION.md。

## 第一轮

读取 `first_stage_current.SYSTEM` 作为现行提示。输入packet保留 `units`（id/text/start等原文位置）、entities和reference。原文单元可通过 `pipeline.batches` 获得；技术分块不是事件时间。

收到文本后用 `first_reply.parse_first_reply` 解析并保存归约审计，然后通过 `scene_progression.accept(packet, data)` 接收、`scene_progression.archive_result(packet, result)` 形成归档。模型返回的版本必须与请求一致。`first_source_restore.restore` 是显式修复工具，不应无条件改写所有输入。

`tests/test_first_r60.py` 使用合成原文验证阶段、环境、world和持久化，不依赖真实小说。第一轮模型仍需实际生成合法材料，不能把夹具当模型效果。

## 第二轮

```python
from tide_narrative.second_stage_current import build_cleaned, CLEANED_SYSTEM, accept_cleaned

wire, local = build_cleaned(first_archive)
# 调用方只把 CLEANED_SYSTEM 和 wire 交给所选模型，local留本地。
# 调用方保存实际请求、参数、原回复，再接收：
result = accept_cleaned(local, model_reply_text)
```

原文档案与清洗来源映射留本地。不要把local、第一轮原始全文再整包追加进第二轮。检查held和引用状态，未定位不等于已有作用全部无效；不得在本地推断新的知情者。

`role_source_wire.role_meaning_view` 读取角色作用，证据另存；`role_source_index.adapt` 把新协议接到已有索引，保留原记录。不要改用历史role-body解析器接收当前role-source回复。

## 第三轮与本地存储

```python
from tide_narrative.layered_index import LayeredIndex
from tide_narrative.role_source_index import adapt
from tide_narrative.scene_linking import SceneLinking
from tide_narrative.material_package import build, verify

index = LayeredIndex("workspace/index.sqlite")  # 先建立父目录
index.ingest("import-version-1", adapt(result))
loop = SceneLinking(index, ["import-version-1"])
# 按第三轮任务接口建立真实未决任务，注入语义检索及模型invoke。
# 确认后的连接由现有接收路径保存，不能靠相邻或相似分数补造。
package = build(index, ["import-version-1"])
verify(package)
index.close()
```

此代码展示存储与归档，不代表已经调用第三轮或补齐关系。第三轮受控工具循环由 `bound_evidence_loop.run_bound_loop` 提供；`invoke(payload, validator, round)` 由调用方实现模型I/O与回执。模型可查找、读取、沿确认边继续查，预算耗尽与未完成必须保留；确认复用不得变成角色新知。`tests/test_bound_evidence_loop.py` 和 `test_reference_linking.py` 提供离线工具调用与预算案例。

`ReferenceLinking` 是特定指称任务入口，有自己的输入协议；不要把最新role-source原包未经适配直接传给旧节点协议。

## 检索与消费

`LocalHttpEncoder` → `VectorSearch` → `FieldSemanticIndex` 是可注入本地向量后端的原型。`from_role_package` 把归档包的已有角色字段做成索引视图，未增加模型抽取轮。

系统候选发现使用discovery；角色候选使用role_candidates并给出已授权allowed集合。库不自动决定故事时点，也不以章节号推知情。世界规则可跨揭示位置查找，其实际适用性仍须判断。

`material_package.read_material`用于查看证据与来源，`read_group`用于明确角色组读取；它们不是六七包正式记忆提交。完整运行闭环仍需独立消费协议。
