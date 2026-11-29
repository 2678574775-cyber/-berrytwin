# 分区 1：垂直 RAG 知识库与视觉测试集（`knowledge_base/`）

本分区存放直接导入 **华为云 AgentArts** 的设施草莓垂直知识库与多模态视觉识别测试素材。

## 目录结构

* `docs/`：存放纯 Markdown（`.md`）知识库文件（**严禁使用 Word / PDF**，确保 RAG 切片检索准确率）：
  1. `01_草莓生育期环境调控标准.md`（覆盖：缓苗期、现蕾开花期、果实膨大期、成熟采收期）
  2. `02_草莓高发病虫害诊治库.md`（覆盖 6 大病虫害 + AI 必问 2 个核实问题 + 无公害安全间隔期）
  3. `03_温室安全护栏与极端天气预案.md`（覆盖权限分级、绝对红线、寒潮/阴雨/高温提前 12~24h 预案）
* `test_images/`：存放 6 张清晰草莓病叶实拍图，文件命名严格对齐 [shared/contract.json](../shared/contract.json)：
  * `01_powdery_mildew.jpg` — 白粉病
  * `02_gray_mold.jpg` — 灰霉病
  * `03_anthracnose.jpg` — 炭疽病
  * `04_spider_mite.jpg` — 红蜘蛛（叶螨）
  * `05_aphid.jpg` — 蚜虫
  * `06_leaf_spot.jpg` — **蛇眼病（叶斑病）**

## 编写红线

* 设备名称只能使用 `补光灯 (grow_light)`、`排风扇 (exhaust_fan)`、`顶窗 (roof_vent)`、`滴灌水泵 (drip_pump)`、`暖风机 (heater)`。
* 生成提示词模板可参考历史任务单 [../知识库搭建/code_artifact.md](../知识库搭建/code_artifact.md)。
