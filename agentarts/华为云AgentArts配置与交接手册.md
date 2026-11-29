# 华为云 AgentArts 配置与队友交接手册（10 分钟接入真 AI）

> **公网数字孪生与 MCP 底座已部署完成，开机自启运行中！**
> * **PC 3D 上帝视角大屏**：`http://8.148.66.64/`
> * **手机端 H5 审批与诊病**：`http://8.148.66.64/mobile`
> * **MCP Streamable HTTP 地址（推荐优先）**：`http://8.148.66.64/mcp`
> * **MCP Legacy SSE 地址（备选兼容）**：`http://8.148.66.64/sse`

---

## 一、你只需要发给队友（或自己登录华为云操作）的内容

无论是你自己在华为云控制台配置，还是直接交给队友接手，只需要按下方 **4 个步骤** 操作即可让华为云大模型直接接管 3D 草莓大棚：

### 步骤 1：导入 3 份垂直 RAG 知识库
1. 在华为云 **AgentArts 控制台** 创建知识库（如 `BerryTwin_Strawberry_KB`）。
2. 将 `knowledge_base/docs/` 下的 3 份**纯 Markdown 文件**导入并切片索引：
   * `01_草莓生育期环境调控标准.md`
   * `02_草莓高发病虫害诊治库.md`
   * `03_温室安全护栏与极端天气预案.md`

### 步骤 2：在 AgentArts 网关创建自定义 MCP Target
1. 进入华为云 AgentArts 左侧导航：**托管与运行 $\rightarrow$ 网关**，选择/新建网关。
2. 在 **关联 Target** 点击 **创建 Target**：
   * **名称**：`berrytwin-greenhouse-mcp`
   * **Target 协议**：`MCP`
   * **类型**：`远程（Remote）`
   * **传输方式**：优先选 **`Streamable HTTP`**，URL 填 **`http://8.148.66.64/mcp`**（如果平台网关版本要求旧版 SSE，则传输方式选 **`SSE`**，URL 填 **`http://8.148.66.64/sse`**）。
   * **鉴权**：当前联调期免鉴权即可直通（如需加 Token，在服务端设置环境变量 `MCP_AUTH_TOKEN` 并在平台填 Bearer Header）。
3. 点击测试/同步工具，应自动识别出 **4 个工具**：
   * `get_greenhouse_status`
   * `control_device`
   * `get_approval_status`
   * `post_ai_advisory`

### 步骤 3：创建智能体 / 工作流并粘贴 System Prompt
1. 新建智能体或工作流，关联步骤 1 的知识库 + 步骤 2 的 `berrytwin-greenhouse-mcp` 工具（以及可选的第三方天气 MCP）。
2. 直接完整复制 [prompts/berrytwin_master_prompt.md](./prompts/berrytwin_master_prompt.md) 粘贴到系统提示词中。
3. 工作流节点编排参考 [workflows/three_workflows_spec.md](./workflows/three_workflows_spec.md)。

### 步骤 4：现场测试“真 AI 操控 3D 大屏”
1. 打开电脑浏览器访问 `http://8.148.66.64/`，同时打开真手机访问 `http://8.148.66.64/mobile`。
2. 在电脑大屏顶部切到 **`🌧️ 阴雨`** 或 **`❄️ 寒潮雪`**（此时你就是上帝，先暂停大屏右上角「🤖 自动托管」方便专门看华为云 AI 自己出手）。
3. 在 AgentArts 对话测试框发送：
   > “请立即巡检当前草莓大棚环境与外部天气，按规范自动执行安全调控或申请高风险人工审批，并用 post_ai_advisory 把诊断建议推送到大屏。”
4. **立刻观察现象**：
   * 大模型会自己调用 `get_greenhouse_status()` 读取你刚刚制造的阴雨/寒潮数据；
   * 阴雨缺光时，大模型调用 `control_device("grow_light", "ON", ...)`，**3D 大屏紫光补光灯瞬间自动亮起**；
   * 寒潮低温需要暖风或开闭顶窗时，大模型调用 `control_device` 会被后端物理护栏拦截，**真手机 `/mobile` 立刻弹出待审批卡片**！

---

## 二、反过来怎么让“上帝视角改天气”自动唤醒华为云 AgentArts？

* 队友在华为云发布工作流/智能体 API 后，把 **API Webhook URL** 与 **Bearer Token** 交回给你；
* 你只需通过服务器环境变量 `AGENTARTS_WEBHOOK_URL` / `AGENTARTS_API_TOKEN` 或调用 `POST http://8.148.66.64/api/agentarts/config` 绑定一次：
  * 以后你在电脑上切任何天气或拉滑块，后端就会**自动向华为云 AgentArts 发唤醒请求 $\rightarrow$ 华为云大模型自己思考并反调 `/mcp` 操控大棚**！
* *(在未绑定外部 Webhook 之前，后端已内置同样一套本地托管策略作为兜底，不影响你随时向评委/队友演示上帝视角全链路。)*
