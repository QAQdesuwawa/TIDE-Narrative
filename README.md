# TIDE-Narrative

把小说、对话与案例整理成有来源、保留信息差的角色材料，并通过本地索引与第三轮工具循环连接相关材料。

本仓库是三轮材料工作流的源码与离线回归快照。与[TIDE-PetLab](https://github.com/QAQdesuwawa/TIDE-Petlab)分离；不包含桌宠运行环境、心理量测或世界模拟器。

## 三轮工作流

| 环节 | 主要职责 | 当前代码入口 |
|---|---|---|
| 第一轮 | 整理连续过程、时间标记、environment与world | `first_stage_current.SYSTEM`、`scene_progression.accept/archive_result` |
| 第二轮 | 用清洗材料整理各角色行为、思想、实际取得与当时称呼 | `second_stage_current.build_cleaned/CLEANED_SYSTEM/accept_cleaned` |
| 第三轮 | 分层检索、读取依据、沿确认关系查找、处理未决衔接 | `scene_linking.SceneLinking`、`bound_evidence_loop.run_bound_loop` |
| 本地 | 引用归约、ID、存储、确认复用、导出与语义候选检索 | `role_source_index`、`material_package`、`field_semantic_index` |

作用是角色侧内容，选取/参考是依据；来源引用不自动等于角色知道。时间先后不自动等于因果，系统实体名不自动等于角色当时认识的称呼。

这是可组合的Python库。第三轮的模型调用由调用方注入，并负责持久化请求、回复与预算；仓库不会默认启动付费实验。历史模块和提示保留以支持依赖与协议追溯，不能凭文件名较新就随意拼接协议。

## 安装与离线验证

Python 3.11或更新版本，核心代码使用标准库。

```shell
python -m pip install -e ".[test]"
python -m pytest -q
python examples/local_retrieval.py
```

示例是人工构造的小案例，只用本地字面检索展示回指与范围，不冒称向量效果。测试使用小型合成夹具，不需要小说、API密钥、GPU或个人文件。

## 本地向量检索

可连接自行启动的兼容 `/v1/embeddings` 的本机服务；模型权重不随仓库分发。

```python
from tide_narrative.local_embeddings import LocalHttpEncoder
from tide_narrative.retrieval import VectorSearch
from tide_narrative.field_semantic_index import FieldSemanticIndex

backend = VectorSearch(LocalHttpEncoder("http://127.0.0.1:8080/v1/embeddings", batch_size=1))
records = [{"id": "case-1", "source": {"document": "example"},
            "content": "店员为顾客更换损坏的杯子。",
            "fields": [{"kind": "交互", "text": "顾客请求换货，店员同意补发",
                        "path": "interaction"}]}]
result = FieldSemanticIndex(records).search("收到破损商品，需要更换", backend)
```

时间、人物、场景字段可以缺省。多个语义入口回指同一材料；候选命中不确认因果、身份或知情。角色检索需传入调用方已授权的材料ID集合，不能把系统搜索结果整包投递给角色。可选GPU辅助模块通过 `NARRATIVE_LLAMA_SERVER` 或PATH定位运行器，设备支持仍需自行配置。

## 文档与状态

- [当前接口指南](docs/WORKFLOW.md)
- [统一职责合同及追加修订](docs/CONSOLIDATED_RESPONSIBILITIES_R74.md)
- [世界依据、角色记忆与运行分支设计](docs/WORLD_AND_ROLE_RETRIEVAL_DESIGN_20261204.md)
- [字段语义索引原型](docs/FIELD_SEMANTIC_INDEX_V1.md)
- [归档包接口](docs/UPSTREAM_ARCHIVE_PACKAGE_V1.md)
- [公开范围与验证边界](docs/PUBLICATION.md)

三轮协议、本地归约、存储和工具循环已实现。字段多向量检索属于原型：当前小样尚未证明优于整段检索。世界调度、通用时点授权和六七包正式消费尚未接通。

`python -m tide_narrative` 保留的是历史单入口流程，不是上述新版三轮编排入口。请按接口指南组合当前模块，不将旧命令当作最新版全链路。

本地原文、实验请求/回包、向量缓存、数据库、模型权重、凭据和一次性实验脚本不在仓库中。文档中的 `output/...` 是未发布的本地证据路径，不是可下载数据集。Apache-2.0许可证沿用本仓库原有版本。
