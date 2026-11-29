# 莓智控（BerryTwin）— 基于华为云 AgentArts 的设施草莓数字孪生与预测性调控智能体

> **参赛赛道**：华为 ICT 创新赛 · 赛道二（华为云 AgentArts 智能体）  
> **全局工程总纲**：[工程计划书.md](./工程计划书.md)  
> **全局统一契约**：[shared/contract.json](./shared/contract.json)

---

## 工程分区导航

| 目录 | 定位与职责 | 核心内容 / 规范文档 |
| :--- | :--- | :--- |
| `shared/` | **全局契约层** | [contract.json](./shared/contract.json) — 锁定 5 传感器、5 设备 ID、风险分级、API 与 3D 节点名 |
| `knowledge_base/` | **RAG 知识库层** | [README.md](./knowledge_base/README.md) — 3 份纯 Markdown 农艺/安全知识库 + 6 张草莓病叶测试图 |
| `backend/` | **后端与 MCP 层** | [README.md](./backend/README.md) — FastAPI 状态机、1Hz 微气候仿真、工单制护栏、`/mcp` 与 `/ws/greenhouse` |
| `agentarts/` | **云端智能体层** | [README.md](./agentarts/README.md) — 华为云 AgentArts 工作流 A/B/C 配置与 System Prompt |
| `assets_3d/` | **3D 建模源工程** | [README.md](./assets_3d/README.md) — Blender 5.3.0 文洛式玻璃温室 + 高架草莓建模脚本与 `.blend` |
| `frontend/` | **统一 Web 前端** | [README.md](./frontend/README.md) — Vite + Three.js，含 `/`（PC 3D 大屏）与 `/mobile`（手机审批/诊病 H5） |
| `docs/` | **路演与交付文档** | [README.md](./docs/README.md) · [demo_script.md](./docs/demo_script.md)（3 幕端到端演示剧本） |

---

## 端口与运行约定（开发期）

* **后端服务（REST + WebSocket + MCP）**：`http://localhost:8000`
  * REST API：`/api/*`
  * WebSocket：`/ws/greenhouse`
  * MCP Endpoint：`/mcp`（需通过华为云 ECS 或 HTTPS 隧道暴露给公网 AgentArts 调用）
* **前端服务（PC 3D 大屏 + 手机 H5）**：`http://localhost:5173`
  * PC 3D 监控大屏：`http://localhost:5173/`
  * 手机自适应审批与诊病 H5：`http://localhost:5173/mobile`

---

## 历史参考文件（已保留原件）

* [项目计划.md](./项目计划.md)（v1.0 宏观概念文档）
* [知识库搭建/code_artifact.md](./知识库搭建/code_artifact.md)（知识库生成提示词任务单）
* `智慧农场.doc`、`计划书.doc`（早期方案草稿）
