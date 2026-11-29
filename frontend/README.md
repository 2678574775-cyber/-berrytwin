# 分区 5：统一数字孪生与移动交互前端（`frontend/`）

采用 **Vite + TypeScript + Three.js** 单一工程，同时承载 PC 3D 数字孪生监控大屏（`/`）与手机自适应 H5（`/mobile`），严格对齐 [../shared/contract.json](../shared/contract.json)。

---

## 一、快速启动

```powershell
cd frontend
npm install   # 首次运行需要
npm run dev   # 启动开发服务器，监听 :5173
```

* **PC 端 3D 监控大屏**：`http://localhost:5173/`
* **手机端自适应审批与诊病 H5**：`http://localhost:5173/mobile`

---

## 二、双模式自动适配（开箱即可演示）

1. **实时后端联机模式（接入 P1 FastAPI 后自动生效）**：
   * 启动时自动探测 `/api/health`（Vite 代理至 `http://localhost:8000`），连通后切换为 WebSocket 实时同步与 REST 工单审批。
2. **独立仿真演示模式（当前无后端时默认激活）**：
   * 内置 1Hz 温室微气候物理仿真、5 项传感器故障模拟滑块、3 幕一键演示预设与 **工单制物理级安全护栏**（`roof_vent`、`drip_pump`、`heater` 均会强制拦截并生成待审批工单）。
   * 通过浏览器 `BroadcastChannel("berrytwin_sync")` 实现 `/` 与 `/mobile` 跨标签页毫秒级实时同步（默认操作员 PIN：`1234`）。

---

## 三、3D 场景联动说明

加载 [public/models/berrytwin_greenhouse.glb](./public/models/berrytwin_greenhouse.glb)，已绑定：
* `grow_light`：切换 `Mat_GrowLight` 紫光自发光 + 4 盏植物补光点光源。
* `exhaust_fan`：`exhaust_fan_blades_1/2` 绕局部 `Z` 轴旋转 + 尾部排风气流粒子。
* `roof_vent`：4 扇交错顶窗按契约角度（`±38°`）绕屋脊铰链平滑掀开。
* `drip_pump`：点亮绿色 `Mat_DripPump_LED` + 4 排高架草莓槽滴水粒子。
* `heater`：点亮 `Mat_HeaterGlow` 橙红热光 + 暖风点光源。
