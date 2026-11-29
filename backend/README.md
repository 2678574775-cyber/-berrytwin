# 分区 2：虚拟硬件、物理仿真与安全护栏后端（`backend/`）

本分区基于 **Python FastAPI** 构建单端口（`:8000`）统一后端，同时提供 REST API、WebSocket 广播与标准 MCP Server。

## 规划模块结构

```text
backend/
├── app/
│   ├── main.py            # FastAPI 入口，统一挂载 /api、/ws/greenhouse、/mcp
│   ├── contract.py        # 启动时读取 ../shared/contract.json 校验字段与权限
│   ├── state_machine.py   # 传感器与 5 大设备状态机
│   ├── physics.py         # 1Hz 轻量微气候物理响应仿真（开灯升照/开风降温等）
│   ├── approval.py        # 工单制物理级安全护栏（PENDING / APPROVED / REJECTED）
│   ├── mcp_server.py      # 暴露 get_greenhouse_status / control_device / get_approval_status
│   ├── ws_manager.py      # WebSocket 连接池与事件广播
│   └── scenarios.py       # 3 幕演示预设与 WEATHER_MODE=live|mock 兜底开关
└── tests/
    ├── test_guardrail.py  # 验证高风险设备绝不能由 AI 绕过审批
    └── test_mcp.py        # 验证 MCP 工具签名、返回值与状态联动
```

## 核心工程铁律

1. **物理级护栏**：`control_device(device_id, action, reason)` **严禁包含 `approved_by_human` 参数**；高风险设备（`roof_vent`、`drip_pump`、`heater`）一律先返回 `NEED_HUMAN_APPROVAL` + `approval_id`，仅当手机 H5 调用 `POST /api/approvals/{approval_id}/decision` 且校验通过后才改写设备状态。
2. **云端可访问性**：开发联调可通过 HTTPS 隧道（Cloudflare Tunnel / frp）将本地 `:8000` 暴露给华为云 AgentArts；赛前推荐直接部署到**华为云 ECS + Nginx HTTPS**，确保零掉线。
