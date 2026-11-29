# 分区 4：Blender 3D 数字孪生资产管线（`assets_3d/`）

本分区基于本地 **Blender 5.3.0**（`D:\blender\blender.exe`）通过纯 Python（`bpy` + `bmesh`）程序化构建，严格对齐 [shared/contract.json](../shared/contract.json)。

---

## 一、已生成资产与实测指标

* **建模脚本**：[scripts/build_greenhouse.py](./scripts/build_greenhouse.py)
* **契约校验脚本**：[scripts/verify_glb.py](./scripts/verify_glb.py)
* **可编辑源工程（`.blend`）**：[scenes/berrytwin_greenhouse.blend](./scenes/berrytwin_greenhouse.blend)（已同步视口实体着色 `diffuse_color`，打开即可见彩色）
* **Three.js 运行时产物（`.glb`）**：[../frontend/public/models/berrytwin_greenhouse.glb](../frontend/public/models/berrytwin_greenhouse.glb)
  * **文件大小**：`2.03 MB`（`2.025 MB`）
  * **总对象数**：`40` 个
  * **总三角面数**：`41,448` tris
* **4 视角验收渲染图**：
  * [renders/01_exterior_iso.png](./renders/01_exterior_iso.png) — 外观 3/4 视角（含入口智慧门牌、踏步与园林绿化底座）
  * [renders/02_interior_closeup.png](./renders/02_interior_closeup.png) — 室内过道特写（双层丰满草莓植株、红粉果成熟度层次、白花与双侧垂挂果实）
  * [renders/03_demo_active_state.png](./renders/03_demo_active_state.png) — 全设备激活动效预览（紫光补光灯 + 向上掀开 $38^\circ$ 顶窗 + 橙红暖风灯丝 + 绿灯水泵）
  * [renders/04_top_back_iso.png](./renders/04_top_back_iso.png) — 后视俯瞰（双负压排风扇镂空安装、水肥罐与离心水泵角落）

---

## 二、造型规格与节点绑定（已通过 GLB 重导验证）

* **温室架构**：双连跨**文洛式尖顶玻璃智能温室**（$8\,\text{m} \times 12\,\text{m}$，屋檐高 $3.20\,\text{m}$，屋脊高 $4.20\,\text{m}$），新增入口智慧门牌（`greenhouse_sign` / `sign_screen`）、室内物联网电控柜（`control_cabinet` / `cabinet_screen`）及外围绿化底座。
* **栽培系统**：4 排**高架无土栽培槽**（72 株双层叶片草莓、1~2 朵白花、红/粉双成熟度垂挂果实）。
* **5 大可控设备节点、枢轴（Origin）与 Three.js 驱动约定**：

| 设备 ID | 父级节点 | 关键子节点 | 材质名 | Three.js 驱动方式 |
| :--- | :--- | :--- | :--- | :--- |
| `grow_light` | `grow_light` | `grow_light_frame_1..4`<br>`grow_light_bulb_1..4` | `Mat_GrowLight` | 切换 `emissive` 为植物紫光并调整 `emissiveIntensity` |
| `exhaust_fan` | `exhaust_fan` | `exhaust_fan_frame_1..2`<br>`exhaust_fan_blades_1..2` | — | 扇叶 Origin 精准位于 `(±2.0, 5.95, 1.80)`（Three.js 对应 `(±2.0, 1.80, -5.95)`），绕自身 `Z` 轴旋转 |
| `roof_vent` | `roof_vent` | `roof_vent_left_1` (`rot.z = +38°`)<br>`roof_vent_left_2` (`rot.z = -38°`)<br>`roof_vent_right_1` (`rot.z = -38°`)<br>`roof_vent_right_2` (`rot.z = +38°`) | `Mat_Glass` | Origin 精准位于屋脊铰链线（`Y_three = 4.20`），绕局部 `Z` 轴平滑插值掀开 |
| `drip_pump` | `drip_pump` | `drip_pump_body`、`drip_pump_led`、`drip_pipes` | `Mat_DripPump_LED` | 开启时点亮绿色 `Mat_DripPump_LED` 并触发草莓槽上方滴水粒子 |
| `heater` | `heater` | `heater_body_1..2`、`heater_coil_1..2` | `Mat_HeaterGlow` | 开启时点亮 `Mat_HeaterGlow` 橙红热光自发光 |

---

## 三、一键重建与校验命令

```powershell
# 重新生成 .blend、导出 .glb 并渲染 4 张验收图
& "D:\blender\blender.exe" --background --python "assets_3d\scripts\build_greenhouse.py"

# 校验导出的 .glb 是否 100% 匹配 shared/contract.json
& "D:\blender\blender.exe" --background --python "assets_3d\scripts\verify_glb.py"
```
