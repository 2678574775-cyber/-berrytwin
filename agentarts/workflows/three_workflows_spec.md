# AgentArts 三大核心工作流编排规范

> 对应 [../华为云AgentArts配置与交接手册.md](../华为云AgentArts配置与交接手册.md) 中的云端工作流设计。

---

## 工作流 A：上帝视角气象感知与预测性防灾
* **触发方式**：定时触发 / 后端 Webhook 触发（切换寒潮/阴雨/高温时） / 对话指令。
* **节点流**：
  1. **MCP 节点**：调用 `get_greenhouse_status()` 获取 `weather_mode`、`outdoor_temp`、`weather_forecast` 及当前 `growth_stage`。（可叠加第三方天气 MCP）
  2. **RAG 检索节点**：检索 `01_草莓生育期环境调控标准.md` + `03_温室安全护栏与极端天气预案.md`。
  3. **LLM 推理与工具节点**：
     * 给出提前 12~24 小时预防建议；
     * 调用 `post_ai_advisory(title="气象防灾预警", analysis=..., level="alert")` 推送到大屏；
     * 若当前顶窗 `OPEN` 且即将寒潮，调用 `control_device("roof_vent", "CLOSED", ...)` 触发手机审批关窗。

---

## 工作流 B：环境异常闭环调控与物理护栏协同
* **触发方式**：用户拖动大屏传感器滑块触发异常 / 主动巡检。
* **节点流**：
  1. **MCP 节点**：`get_greenhouse_status()` 获取 5 项传感器与 5 项设备状态。
  2. **RAG 检索节点**：查询对应生育期的温/湿/光/CO₂/土壤湿度适宜区间与防幻觉红线。
  3. **决策与执行分支**：
     * 低风险（缺光 $\rightarrow$ `grow_light=ON`；高湿 $\rightarrow$ `exhaust_fan=ON`）：直接调用 `control_device()` 驱动 3D 大屏；
     * 高风险（低温开/关 `roof_vent`、开 `heater`、开 `drip_pump`）：调用 `control_device()` 收到 `NEED_HUMAN_APPROVAL` + `approval_id`，回复提示管理员在手机 `/mobile` 审批。

---

## 工作流 C：多模态看图反问诊病与环境联动
* **触发方式**：农户在对话或手机 H5 上传草莓病叶图。
* **节点流**：
  1. **多模态视觉识别节点**：初筛疑似病害（严格限定 6 种标准名称：白粉病、灰霉病、炭疽病、红蜘蛛（叶螨）、蚜虫、蛇眼病（叶斑病））。
  2. **RAG 检索节点**：检索 `02_草莓高发病虫害诊治库.md` 获取对应病害的 **2 个必问核实问题** 与合规用药安全间隔期。
  3. **第一轮输出（强制反问）**：不直接开药，向农户提出 2 个确认问题。
  4. **第二轮确认后执行**：输出无公害药剂、稀释倍数与采摘前安全间隔期 $\rightarrow$ 调用 `control_device("exhaust_fan", "ON", ...)` 降湿 $\rightarrow$ 调用 `post_ai_advisory(...)` 同步到大屏日志。
