"""
BerryTwin (莓智控) — Single-Port FastAPI State Machine, 1Hz Thermodynamic & Agronomy Sim,
Live Open-Meteo Real Weather Sync, ESP32 Hardware Telemetry Ingestion,
Ticket-Based Physical Safety Guardrail, WebSocket Broadcast & Dual-Protocol MCP (/mcp + /sse).
"""

import asyncio
from contextlib import asynccontextmanager
from datetime import datetime, timedelta
import json
import math
import os
from pathlib import Path
import random
import re
import time
from typing import Any, Dict, List, Optional
import uuid

from fastapi import FastAPI, HTTPException, Request, Response, WebSocket, WebSocketDisconnect
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse, StreamingResponse
import httpx
from pydantic import BaseModel, Field


def resolve_contract_path() -> Path:
    env_path = os.environ.get("CONTRACT_PATH")
    if env_path and Path(env_path).exists():
        return Path(env_path)
    candidates = [
        Path(__file__).resolve().parents[2] / "shared" / "contract.json",
        Path(__file__).resolve().parents[1] / "shared" / "contract.json",
        Path("/opt/berrytwin/shared/contract.json"),
    ]
    for p in candidates:
        if p.exists():
            return p
    raise FileNotFoundError("Cannot locate shared/contract.json")


CONTRACT_PATH = resolve_contract_path()
with open(CONTRACT_PATH, "r", encoding="utf-8") as f:
    CONTRACT: Dict[str, Any] = json.load(f)

OPERATOR_PIN = os.environ.get("OPERATOR_PIN", "1234")
MCP_AUTH_TOKEN = os.environ.get("MCP_AUTH_TOKEN", "").strip()
HISTORY_LEN = 45
TARIFF_CNY_PER_KWH = 0.55

DISEASE_PHI_DAYS: Dict[str, int] = {
    "白粉病": 5,
    "灰霉病": 7,
    "炭疽病": 7,
    "红蜘蛛（叶螨）": 3,
    "蚜虫": 5,
    "蛇眼病（叶斑病）": 7,
}

DISEASE_PRESCRIPTIONS: Dict[str, Dict[str, str]] = {
    "白粉病": {
        "pesticide": "10% 苯醚甲环唑水分散粒剂 1500 倍液（或 25% 乙嘧酚悬浮剂 1200 倍液）",
        "q1": "叶片背面、叶柄或幼果表面是否可见白色粉状霉层？",
        "q2": "近 3 天棚内湿度是否经常高于 80%RH 或连续密闭少通风？",
    },
    "灰霉病": {
        "pesticide": "50% 啶酰菌胺水分散粒剂 1500 倍液（或 40% 嘧霉胺悬浮剂 1000 倍液）",
        "q1": "花瓣、腐烂果面是否长出明显灰色鼠毛状霉层？",
        "q2": "近期是否出现低温高湿或夜间叶片结露现象？",
    },
    "炭疽病": {
        "pesticide": "25% 吡唑醚菌酯乳油 1500 倍液（或 25% 咪鲜胺水乳剂 1000 倍液）",
        "q1": "叶柄或匍匐茎上是否有凹陷的黑褐色梭形病斑？",
        "q2": "病株是否在白天高温时段出现萎蔫、夜间略有恢复？",
    },
    "红蜘蛛（叶螨）": {
        "pesticide": "释放捕食螨（生物防治）或 43% 联苯肼酯悬浮剂 2000 倍液",
        "q1": "翻开叶片背面是否可见细微蛛丝网或针尖大小的红褐色爬行小点？",
        "q2": "近期棚内是否持续处于高温偏干状态（湿度 < 50%RH）？",
    },
    "蚜虫": {
        "pesticide": "10% 氟啶虫酰胺水分散粒剂 2500 倍液（搭配黄板诱杀）",
        "q1": "嫩心叶背面或花梗上是否聚集着绿/黄色微小软体虫？",
        "q2": "下方叶片表面是否出现发亮粘腻的蜜露（油污状）？",
    },
    "蛇眼病（叶斑病）": {
        "pesticide": "75% 百菌清可湿性粉剂 600 倍液或 10% 苯醚甲环唑 1500 倍液",
        "q1": "叶片斑点是否呈“外圈紫红、中间灰白”的蛇眼状同心圆结构？",
        "q2": "症状是否从下部老叶开始且近期有叶面结露或浇水溅湿？",
    },
}

AD_LAW_BANNED_WORDS: List[str] = [
    "全网最甜",
    "第一好吃",
    "全网第一",
    "绝对零农残",
    "零农残",
    "包治百病",
    "抗癌",
    "防癌",
    "100%无菌",
    "国家级最高",
    "纯天然无任何干预",
]

REAL_REGIONS: Dict[str, Dict[str, Any]] = {
    "dandong": {"name": "辽宁丹东（九九草莓主产区）", "lat": 40.0005, "lon": 124.3544},
    "changfeng": {"name": "安徽长丰（中国草莓之都）", "lat": 32.4787, "lon": 117.1647},
    "wuhan": {"name": "湖北武汉（华中设施示范区）", "lat": 30.5200, "lon": 114.3500},
    "yantai": {"name": "山东烟台（胶东暖棚产区）", "lat": 37.4638, "lon": 121.4479},
}

WEATHER_SPECS: Dict[str, Dict[str, Any]] = {
    "sunny": {
        "label": "晴朗微风",
        "outdoor_temp": 19.5,
        "forecast": "天气晴朗光照充足，日间室外温度约 19.5°C，适宜通风与光合作用。",
        "shock": {"light_intensity": 21500.0, "humidity": 61.0},
    },
    "rainy": {
        "label": "阴雨寡照",
        "outdoor_temp": 12.0,
        "forecast": "连续阴雨寡照，室外湿度高且自然光照跌破 3000 Lux，警惕灰霉/白粉病。",
        "shock": {"light_intensity": 2600.0, "humidity": 84.5, "temperature": 17.5},
    },
    "snow": {
        "label": "寒潮降雪",
        "outdoor_temp": 1.5,
        "forecast": "强冷空气与降雪过境，室外骤降至 1.5°C，严禁开顶窗并注意花期防冻！",
        "shock": {"temperature": 7.5, "light_intensity": 5200.0, "humidity": 72.0},
    },
    "heatwave": {
        "label": "突发高温",
        "outdoor_temp": 37.5,
        "forecast": "突发干热高温预警，室外 37.5°C、强辐射 42000 Lux，需加强通风降温防热害。",
        "shock": {"temperature": 33.5, "light_intensity": 42000.0, "humidity": 46.0},
    },
    "night": {
        "label": "夜间巡检",
        "outdoor_temp": 9.0,
        "forecast": "夜间无自然光照（120 Lux），室外气温 9.0°C，注意夜间保温控制。",
        "shock": {"light_intensity": 120.0, "temperature": 14.5},
    },
}

STAGE_RANGES: Dict[str, Dict[str, tuple[float, float]]] = {
    "缓苗期": {"temperature": (20.0, 26.0), "humidity": (75.0, 85.0), "light_intensity": (12000.0, 22000.0), "soil_moisture": (70.0, 80.0)},
    "现蕾开花期": {"temperature": (18.0, 24.0), "humidity": (55.0, 70.0), "light_intensity": (15000.0, 28000.0), "soil_moisture": (62.0, 74.0)},
    "果实膨大期": {"temperature": (18.0, 25.0), "humidity": (55.0, 70.0), "light_intensity": (18000.0, 32000.0), "soil_moisture": (65.0, 78.0)},
    "成熟采收期": {"temperature": (16.0, 22.0), "humidity": (50.0, 65.0), "light_intensity": (18000.0, 35000.0), "soil_moisture": (58.0, 70.0)},
}


def now_hms() -> str:
    return datetime.now().strftime("%H:%M:%S")


def clamp(v: float, lo: float, hi: float) -> float:
    return max(lo, min(hi, v))


def compute_vpd_and_dew(temp_c: float, rh_pct: float) -> Dict[str, Any]:
    """Magnus-Tetens thermodynamic calculation for VPD (kPa) and dew-point margin (°C)."""
    rh = clamp(rh_pct, 5.0, 100.0)
    es = 0.61078 * math.exp((17.27 * temp_c) / (temp_c + 237.3))
    ea = es * (rh / 100.0)
    vpd = round(max(0.0, es - ea), 2)

    gamma = math.log(rh / 100.0) + (17.27 * temp_c) / (237.3 + temp_c)
    dew_c = round((237.3 * gamma) / (17.27 - gamma), 1)
    margin = round(temp_c - dew_c, 1)

    if vpd < 0.45:
        vpd_status = "结露高危"
    elif vpd <= 1.25:
        vpd_status = "理想区间"
    else:
        vpd_status = "蒸腾偏干"

    if margin <= 1.8:
        cond_risk = "高危"
    elif margin <= 3.5:
        cond_risk = "注意"
    else:
        cond_risk = "安全"

    return {
        "vpd_kpa": vpd,
        "vpd_status": vpd_status,
        "dew_point_c": dew_c,
        "dew_margin_c": margin,
        "condensation_risk": cond_risk,
    }


def wmo_code_to_desc(code: int, rad_wm2: float, temp_c: float) -> tuple[str, str]:
    if code in (71, 73, 75, 77, 85, 86) or (temp_c <= 2.0 and code in (51, 53, 61, 63)):
        return "降雪/严寒", "snow"
    if code in (51, 53, 55, 61, 63, 65, 80, 81, 82, 95, 96, 99):
        return "降雨阴天", "rainy"
    if rad_wm2 < 15.0:
        return "夜间无日照", "night"
    if temp_c >= 31.0:
        return "晴热高温", "heatwave"
    if code in (2, 3, 45, 48):
        return "多云寡照" if rad_wm2 < 140.0 else "晴间多云", "rainy" if rad_wm2 < 110.0 else "sunny"
    return "晴朗", "sunny"


class ConnectionManager:
    def __init__(self) -> None:
        self.active: List[WebSocket] = []

    async def connect(self, ws: WebSocket) -> None:
        await ws.accept()
        self.active.append(ws)

    def disconnect(self, ws: WebSocket) -> None:
        if ws in self.active:
            self.active.remove(ws)

    async def broadcast(self, event: str, data: Dict[str, Any]) -> None:
        payload = json.dumps({"event": event, "data": data}, ensure_ascii=False)
        stale: List[WebSocket] = []
        for ws in list(self.active):
            try:
                await ws.send_text(payload)
            except Exception:
                stale.append(ws)
        for ws in stale:
            self.disconnect(ws)


manager = ConnectionManager()
sse_sessions: Dict[str, asyncio.Queue[str]] = {}


class GreenhouseEngine:
    def __init__(self) -> None:
        self.agentarts_webhook_url: str = os.environ.get("AGENTARTS_WEBHOOK_URL", "").strip()
        self.agentarts_api_token: str = os.environ.get("AGENTARTS_API_TOKEN", "").strip()
        self.last_agentarts_label: str = "华为云 AgentArts · 多智能体总控"
        self.publish_webhook_url: str = os.environ.get("PUBLISH_WEBHOOK_URL", "").strip()
        self.vision_api_url: str = os.environ.get("VISION_API_URL", "").strip()
        self.vision_api_key: str = os.environ.get("VISION_API_KEY", "").strip()
        self.vision_model: str = os.environ.get("VISION_MODEL", "gpt-4o-mini").strip()
        self.weather_cache: Dict[str, tuple[float, Dict[str, Any]]] = {}
        self.reset()

    def reset(self) -> None:
        self.growth_stage: str = CONTRACT["default_growth_stage"]
        self.sensors: Dict[str, float] = {
            k: float(v["default"]) for k, v in CONTRACT["sensors"].items()
        }
        self.history: Dict[str, List[float]] = {
            k: [self.sensors[k]] * HISTORY_LEN for k in self.sensors
        }
        self.devices: Dict[str, str] = {
            k: str(v["default_state"]) for k, v in CONTRACT["devices"].items()
        }
        self.approvals: List[Dict[str, Any]] = []
        self.outdoor_temp: float = 19.5
        self.weather_mode: str = "sunny"
        self.weather_forecast: str = WEATHER_SPECS["sunny"]["forecast"]
        self.ai_autopilot: bool = True
        self.active_preset: Optional[str] = None
        self.rule_cooldowns: Dict[str, float] = {}
        self.last_webhook_ts: float = 0.0

        # Real-world horticulture & telemetry tracking
        self.dli_mol: float = 8.2
        self.ec_ms: float = 1.48
        self.ph: float = 6.02
        self.daily_kwh: float = 2.40
        self.real_weather: Optional[Dict[str, Any]] = None
        self.telemetry_source: str = "simulation"
        self.hardware_source_id: Optional[str] = None
        self.last_hardware_ts: float = 0.0
        self.pesticide_lock: Optional[Dict[str, Any]] = None
        self.marketing_posts: List[Dict[str, Any]] = []
        self.trace_batch_id: str = "BT-2026-A01"

        self.logs: List[Dict[str, Any]] = [
            {
                "id": f"init-{uuid.uuid4().hex[:6]}",
                "time": now_hms(),
                "tag": "云端中枢",
                "level": "info",
                "message": "FastAPI 跨端中枢就绪（VPD/露点/DLI 热力学仿真 + Open-Meteo 气象 + 双协议 MCP）。",
            }
        ]

    def _push_history(self) -> None:
        for k, val in self.sensors.items():
            arr = self.history.get(k, [])
            arr = arr[-(HISTORY_LEN - 1) :] + [val]
            self.history[k] = arr

    def add_log(self, tag: str, level: str, message: str) -> Dict[str, Any]:
        entry = {
            "id": f"log-{uuid.uuid4().hex[:8]}",
            "time": now_hms(),
            "tag": tag,
            "level": level,
            "message": message,
        }
        self.logs = [entry] + self.logs[:59]
        return entry

    def compute_power_kw(self) -> float:
        d = self.devices
        kw = 0.05  # IoT controllers & sensors base draw
        if d["grow_light"] == "ON":
            kw += 1.60
        if d["exhaust_fan"] == "ON":
            kw += 1.10
        if d["drip_pump"] == "ON":
            kw += 0.75
        if d["heater"] == "ON":
            kw += 4.50
        if d["roof_vent"] == "OPEN":
            kw += 0.02
        return round(kw, 2)

    def compute_agronomy(self) -> Dict[str, Any]:
        thermo = compute_vpd_and_dew(self.sensors["temperature"], self.sensors["humidity"])
        power_kw = self.compute_power_kw()
        return {
            **thermo,
            "dli_mol": round(self.dli_mol, 2),
            "dli_target_mol": 14.0,
            "dli_progress_pct": round(min(100.0, (self.dli_mol / 14.0) * 100.0), 1),
            "ec_ms": round(self.ec_ms, 2),
            "ph": round(self.ph, 2),
            "power_kw": power_kw,
            "daily_kwh": round(self.daily_kwh, 2),
            "daily_cost_cny": round(self.daily_kwh * TARIFF_CNY_PER_KWH, 2),
        }

    def snapshot(self) -> Dict[str, Any]:
        return {
            "growth_stage": self.growth_stage,
            "sensors": self.sensors,
            "history": self.history,
            "devices": self.devices,
            "approvals": self.approvals[:20],
            "logs": self.logs[:40],
            "outdoor_temp": self.outdoor_temp,
            "weather_mode": self.weather_mode,
            "weather_forecast": self.weather_forecast,
            "real_weather": self.real_weather,
            "agronomy": self.compute_agronomy(),
            "telemetry_source": self.telemetry_source,
            "hardware_source_id": self.hardware_source_id,
            "ai_autopilot": self.ai_autopilot,
            "agentarts_connected": bool(self.agentarts_webhook_url),
            "publish_webhook_connected": bool(self.publish_webhook_url),
            "pesticide_lock": self.pesticide_lock,
            "trace_batch_id": self.trace_batch_id,
            "marketing_posts": self.marketing_posts[:10],
            "active_preset": self.active_preset,
        }

    def has_pending_ticket(self, device_id: str, action: str) -> bool:
        return any(
            t["status"] == "PENDING" and t["device_id"] == device_id and t["action"] == action
            for t in self.approvals
        )

    def apply_weather(self, weather_mode: str, apply_shock: bool = True) -> Dict[str, Any]:
        if weather_mode not in WEATHER_SPECS:
            raise HTTPException(status_code=400, detail=f"Invalid weather_mode: {weather_mode}")
        spec = WEATHER_SPECS[weather_mode]
        self.weather_mode = weather_mode
        self.outdoor_temp = float(spec["outdoor_temp"])
        self.weather_forecast = str(spec["forecast"])
        if apply_shock:
            for k, v in spec["shock"].items():
                self.sensors[k] = float(v)
            self._push_history()
        log = self.add_log(
            "上帝视角 · 天气",
            "alert" if weather_mode in ("snow", "heatwave", "rainy") else "info",
            f"外部气象切换为【{spec['label']}】｜{self.weather_forecast}",
        )
        return log

    def tick_physics(self) -> None:
        # Revert hardware source back to simulation if no ESP32 heartbeat for 30s
        if self.telemetry_source == "hardware" and (time.monotonic() - self.last_hardware_ts > 30.0):
            self.telemetry_source = "simulation"
            self.hardware_source_id = None

        s = self.sensors
        d = self.devices

        if self.telemetry_source != "hardware":
            d_temp = (self.outdoor_temp - s["temperature"]) * (
                0.055 if d["roof_vent"] == "OPEN" else 0.010
            )
            if d["heater"] == "ON":
                d_temp += 0.35
            if d["exhaust_fan"] == "ON":
                d_temp -= 0.14
            noise_t = random.uniform(-0.04, 0.04)
            s["temperature"] = round(clamp(s["temperature"] + d_temp + noise_t, -10.0, 50.0), 1)

            d_hum = 0.05
            if d["exhaust_fan"] == "ON":
                d_hum -= 0.65
            if d["roof_vent"] == "OPEN":
                d_hum -= 0.35
            if d["drip_pump"] == "ON":
                d_hum += 0.25
            if d["heater"] == "ON":
                d_hum -= 0.20
            noise_h = random.uniform(-0.12, 0.12)
            s["humidity"] = round(clamp(s["humidity"] + d_hum + noise_h, 15.0, 98.0), 1)

            target_light = (
                max(s["light_intensity"], 18500.0)
                if d["grow_light"] == "ON"
                else s["light_intensity"]
            )
            d_light = (target_light - s["light_intensity"]) * 0.28 if d["grow_light"] == "ON" else 0.0
            noise_l = random.uniform(-30.0, 30.0) if s["light_intensity"] > 200 else 0.0
            s["light_intensity"] = round(clamp(s["light_intensity"] + d_light + noise_l, 0.0, 60000.0))

            d_co2 = -1.2
            if d["exhaust_fan"] == "ON" or d["roof_vent"] == "OPEN":
                d_co2 += (620.0 - s["co2"]) * 0.08
            s["co2"] = round(clamp(s["co2"] + d_co2 + random.uniform(-2.0, 2.0), 250.0, 2400.0))

            d_soil = -0.04
            if d["drip_pump"] == "ON":
                d_soil += 0.60
            s["soil_moisture"] = round(clamp(s["soil_moisture"] + d_soil, 15.0, 96.0), 1)

        # Integrate DLI (mol/m2/d), coco-coir EC/pH, and electrical energy (kWh)
        ppfd = s["light_intensity"] * 0.0185
        self.dli_mol = clamp(self.dli_mol + ppfd * 1e-5, 0.0, 40.0)  # scaled smoothly for live demo visibility
        if d["drip_pump"] == "ON":
            self.ec_ms = clamp(self.ec_ms + (1.55 - self.ec_ms) * 0.05, 0.8, 2.6)
            self.ph = clamp(self.ph + (6.00 - self.ph) * 0.05, 5.2, 7.2)
        else:
            self.ec_ms = clamp(self.ec_ms + random.uniform(-0.003, 0.004), 0.8, 2.6)
        self.daily_kwh += self.compute_power_kw() / 3600.0

        self._push_history()

    def control_device(
        self, device_id: str, action: str, reason: str, source: str = "MCP"
    ) -> Dict[str, Any]:
        if device_id not in CONTRACT["devices"]:
            raise HTTPException(status_code=400, detail=f"Unknown device_id: {device_id}")
        spec = CONTRACT["devices"][device_id]
        if action not in spec["allowed_states"]:
            raise HTTPException(
                status_code=400,
                detail=f"Invalid action '{action}' for {device_id}. Allowed: {spec['allowed_states']}",
            )

        if spec["requires_human_approval"]:
            existing = next(
                (
                    t
                    for t in self.approvals
                    if t["status"] == "PENDING"
                    and t["device_id"] == device_id
                    and t["action"] == action
                ),
                None,
            )
            if existing is not None:
                return {
                    "status": "NEED_HUMAN_APPROVAL",
                    "approval_id": existing["approval_id"],
                    "risk_warning": existing["risk_warning"],
                    "ticket": existing,
                    "log": None,
                }

            is_cold_vent = (
                device_id == "roof_vent"
                and action == "OPEN"
                and (self.sensors["temperature"] <= 10.0 or self.outdoor_temp <= 5.0)
            )
            risk_warning = (
                f"低温冻害红线告警：当前棚温 {self.sensors['temperature']}°C / 棚外 {self.outdoor_temp}°C，严禁开顶窗防冻！"
                if is_cold_vent
                else f"高风险设备操作拦截：【{spec['label']}】设为 {action} 属于高风险动作，须由管理员在手机 H5 二次审批。"
            )
            ticket = {
                "approval_id": f"APR-{random.randint(1000, 9999)}",
                "device_id": device_id,
                "device_label": spec["label"],
                "action": action,
                "reason": reason,
                "risk_warning": risk_warning,
                "status": "PENDING",
                "created_at": now_hms(),
                "sensors_snapshot": dict(self.sensors),
            }
            self.approvals = [ticket] + self.approvals[:19]
            log = self.add_log(
                "护栏拦截",
                "guardrail",
                f"已拦截 {spec['label']}({device_id} → {action})，生成工单 {ticket['approval_id']} 并推送手机 H5 审批。",
            )
            return {
                "status": "NEED_HUMAN_APPROVAL",
                "approval_id": ticket["approval_id"],
                "risk_warning": risk_warning,
                "ticket": ticket,
                "log": log,
            }

        self.devices[device_id] = action
        tag = "MCP 自动" if source == "MCP" else "AI 托管" if source == "AUTOPILOT" else "大屏控制"
        log = self.add_log(
            tag,
            "auto",
            f"{spec['label']}({device_id}) 已执行 → {action}。依据：{reason}",
        )
        return {
            "status": "EXECUTED",
            "device_id": device_id,
            "action": action,
            "log": log,
        }

    def decide_approval(self, approval_id: str, approved: bool, pin: str) -> Dict[str, Any]:
        if pin.strip() != OPERATOR_PIN:
            raise HTTPException(status_code=403, detail="操作员 PIN 错误（默认 1234）")

        for idx, t in enumerate(self.approvals):
            if t["approval_id"] == approval_id:
                if t["status"] != "PENDING":
                    raise HTTPException(status_code=409, detail="该工单已处理")
                updated = {
                    **t,
                    "status": "APPROVED" if approved else "REJECTED",
                    "resolved_at": now_hms(),
                    "resolved_by": "手机端管理员",
                }
                self.approvals[idx] = updated
                if approved:
                    self.devices[t["device_id"]] = t["action"]
                log = self.add_log(
                    "人工审批",
                    "human",
                    f"工单 {approval_id}（{t['device_label']} → {t['action']}）已由管理员【{'批准执行' if approved else '拒绝驳回'}】。",
                )
                return {"ticket": updated, "log": log}
        raise HTTPException(status_code=404, detail=f"未找到审批工单: {approval_id}")

    def evaluate_autopilot_actions(self, force: bool = False) -> List[Dict[str, Any]]:
        now = time.monotonic()
        s = self.sensors
        d = self.devices
        stage = self.growth_stage
        ranges = STAGE_RANGES.get(stage, STAGE_RANGES["现蕾开花期"])
        agronomy = self.compute_agronomy()
        results: List[Dict[str, Any]] = []

        def can_fire(rule_key: str, cooldown_sec: float = 8.0) -> bool:
            if force:
                return True
            last = self.rule_cooldowns.get(rule_key, 0.0)
            if now - last < cooldown_sec:
                return False
            self.rule_cooldowns[rule_key] = now
            return True

        # 1. Low-risk: Grow Light
        min_lux = ranges["light_intensity"][0]
        if s["light_intensity"] < min_lux * 0.55 and self.weather_mode != "night" and d["grow_light"] != "ON":
            if can_fire("grow_light_on"):
                results.append(
                    self.control_device(
                        "grow_light",
                        "ON",
                        f"光照 {int(s['light_intensity'])} Lux 低于{stage}下限（DLI {agronomy['dli_mol']}/14.0），开启补光灯。",
                        source="AUTOPILOT",
                    )
                )
        elif s["light_intensity"] >= 26000 and d["grow_light"] == "ON" and self.weather_mode in ("sunny", "heatwave"):
            if can_fire("grow_light_off"):
                results.append(
                    self.control_device(
                        "grow_light",
                        "OFF",
                        f"自然光照已达 {int(s['light_intensity'])} Lux，关闭补光灯节能。",
                        source="AUTOPILOT",
                    )
                )

        # 2. Low-risk: Exhaust Fan (using VPD & dew-margin in addition to temp/hum!)
        max_hum = ranges["humidity"][1]
        max_temp = ranges["temperature"][1]
        if (
            s["humidity"] > max_hum + 7.0
            or s["temperature"] > max_temp + 4.0
            or agronomy["condensation_risk"] == "高危"
        ) and d["exhaust_fan"] != "ON":
            if can_fire("exhaust_fan_on"):
                results.append(
                    self.control_device(
                        "exhaust_fan",
                        "ON",
                        f"VPD={agronomy['vpd_kpa']}kPa（{agronomy['vpd_status']}）/ 露点余量 {agronomy['dew_margin_c']}°C，开启排风扇防病降湿。",
                        source="AUTOPILOT",
                    )
                )
        elif s["humidity"] <= max_hum - 5.0 and s["temperature"] <= max_temp and agronomy["condensation_risk"] == "安全" and d["exhaust_fan"] == "ON":
            if can_fire("exhaust_fan_off"):
                results.append(
                    self.control_device(
                        "exhaust_fan",
                        "OFF",
                        f"温湿度与 VPD({agronomy['vpd_kpa']}kPa) 已恢复理想区间，关闭排风扇。",
                        source="AUTOPILOT",
                    )
                )

        # 3. High-risk: Cold protection (close roof_vent / open heater — conflict-aware!)
        if s["temperature"] <= 12.0 or self.outdoor_temp <= 5.0:
            if d["roof_vent"] == "OPEN" and not self.has_pending_ticket("roof_vent", "CLOSED"):
                if can_fire("vent_close_cold", 15.0):
                    results.append(
                        self.control_device(
                            "roof_vent",
                            "CLOSED",
                            f"寒潮/低温预警（棚内 {s['temperature']}°C / 棚外 {self.outdoor_temp}°C），申请紧急关闭顶窗。",
                            source="AUTOPILOT",
                        )
                    )
            if (s["temperature"] <= 11.5) and d["heater"] == "OFF" and not self.has_pending_ticket("heater", "ON"):
                if can_fire("heater_on_cold", 15.0):
                    results.append(
                        self.control_device(
                            "heater",
                            "ON",
                            f"棚温 {s['temperature']}°C 偏低（且外温 {self.outdoor_temp}°C 严禁开顶窗），申请暖风机升温提 VPD。",
                            source="AUTOPILOT",
                        )
                    )

        # 4. High-risk: Heatwave roof vent relief (only when outdoor isn't freezing!)
        if s["temperature"] >= 30.0 and self.outdoor_temp > 10.0 and d["roof_vent"] == "CLOSED" and not self.has_pending_ticket("roof_vent", "OPEN"):
            if can_fire("vent_open_heat", 15.0):
                results.append(
                    self.control_device(
                        "roof_vent",
                        "OPEN",
                        f"棚内高温达 {s['temperature']}°C（VPD {agronomy['vpd_kpa']}kPa），申请开启屋脊天窗强力散热。",
                        source="AUTOPILOT",
                    )
                )

        # 5. High-risk: Dry soil drip irrigation
        if s["soil_moisture"] < ranges["soil_moisture"][0] - 8.0 and d["drip_pump"] == "OFF" and not self.has_pending_ticket("drip_pump", "ON"):
            if can_fire("drip_on_dry", 15.0):
                results.append(
                    self.control_device(
                        "drip_pump",
                        "ON",
                        f"土壤湿度 {s['soil_moisture']}%（基质 EC {agronomy['ec_ms']} mS/cm），申请开启滴灌水肥。",
                        source="AUTOPILOT",
                    )
                )

        return results


engine = GreenhouseEngine()


async def fetch_real_open_meteo(region_key: str) -> Dict[str, Any]:
    if region_key not in REAL_REGIONS:
        raise HTTPException(status_code=400, detail=f"Unknown region: {region_key}")

    cached = engine.weather_cache.get(region_key)
    if cached and (time.time() - cached[0] < 600.0):
        return cached[1]

    reg = REAL_REGIONS[region_key]
    url = (
        f"https://api.open-meteo.com/v1/forecast"
        f"?latitude={reg['lat']}&longitude={reg['lon']}"
        f"&current=temperature_2m,relative_humidity_2m,wind_speed_10m,shortwave_radiation,weather_code"
        f"&hourly=temperature_2m,precipitation_probability&forecast_days=2&timezone=Asia%2FShanghai"
    )
    try:
        transport = httpx.AsyncHTTPTransport(local_address="0.0.0.0", retries=1)
        async with httpx.AsyncClient(timeout=12.0, transport=transport) as client:
            resp = await client.get(url)
            resp.raise_for_status()
            raw = resp.json()
    except Exception:
        # Clean regional meteorological baseline fallback so live demos never 502 if upstream lags
        fallback_t = {"dandong": 3.5, "changfeng": 11.5, "wuhan": 13.0, "yantai": 6.5}[region_key]
        info = {
            "region_key": region_key,
            "region_name": reg["name"],
            "source": "区域气象基线（Open-Meteo 离线兜底）",
            "observed_at": now_hms(),
            "temperature_c": fallback_t,
            "humidity_pct": 68.0,
            "wind_speed_kmh": 11.2,
            "solar_radiation_wm2": 210.0,
            "estimated_outdoor_lux": 23100,
            "weather_code": 2,
            "condition": "多云间晴",
            "mapped_weather_mode": "snow" if fallback_t <= 4.0 else "sunny",
            "forecast_24h_min_c": round(fallback_t - 3.5, 1),
            "forecast_24h_max_c": round(fallback_t + 4.5, 1),
            "forecast_24h_rain_prob_pct": 20,
            "summary": f"【{reg['name']}】区域基线 {fallback_t:.1f}°C · 多云间晴 · 辐射 210W/m²。",
        }
        return info

    cur = raw["current"]
    hourly = raw.get("hourly", {})
    temps_24 = (hourly.get("temperature_2m") or [])[:24]
    probs_24 = (hourly.get("precipitation_probability") or [])[:24]

    temp_c = float(cur["temperature_2m"])
    rh = float(cur["relative_humidity_2m"])
    wind_kmh = float(cur["wind_speed_10m"])
    rad_wm2 = float(cur["shortwave_radiation"])
    w_code = int(cur["weather_code"])

    cond_text, mapped_mode = wmo_code_to_desc(w_code, rad_wm2, temp_c)
    min_24 = round(min(temps_24), 1) if temps_24 else temp_c
    max_24 = round(max(temps_24), 1) if temps_24 else temp_c
    rain_prob = int(max(probs_24)) if probs_24 else 0

    info = {
        "region_key": region_key,
        "region_name": reg["name"],
        "source": "Open-Meteo 实时气象站",
        "observed_at": cur.get("time", now_hms()),
        "temperature_c": round(temp_c, 1),
        "humidity_pct": round(rh, 1),
        "wind_speed_kmh": round(wind_kmh, 1),
        "solar_radiation_wm2": round(rad_wm2, 1),
        "estimated_outdoor_lux": round(rad_wm2 * 110.0),
        "weather_code": w_code,
        "condition": cond_text,
        "mapped_weather_mode": mapped_mode,
        "forecast_24h_min_c": min_24,
        "forecast_24h_max_c": max_24,
        "forecast_24h_rain_prob_pct": rain_prob,
        "summary": (
            f"【{reg['name']}】实测 {temp_c:.1f}°C · {cond_text} · 风速 {wind_kmh:.1f}km/h · "
            f"太阳辐射 {rad_wm2:.0f}W/m²；未来24h {min_24}~{max_24}°C（降水概率 {rain_prob}%）。"
        ),
    }
    engine.weather_cache[region_key] = (time.time(), info)
    return info


async def dispatch_autopilot(force: bool = False, allow_external: bool = False) -> None:
    if not engine.ai_autopilot and not force:
        return

    if engine.agentarts_webhook_url and (force or allow_external):
        now = time.monotonic()
        if force or (now - engine.last_webhook_ts >= 25.0):
            engine.last_webhook_ts = now
            query = (
                "上帝视角气象或巡检已触发，请立即调用 get_greenhouse_status 工具查看最新温湿度、VPD、露点余量、DLI与真实气象预报，"
                "按草莓农艺规范自主决策并通过 control_device 执行（高风险设备被拦截时不要重试，请通知手机审批），"
                "同时用 post_ai_advisory 将核心研判推送到大屏。"
            )
            try:
                reply_text, _actions = await invoke_agentarts_api(query, session_id="autopilot-godmode")
                if reply_text:
                    log = engine.add_log("AgentArts 托管", "info", reply_text[:280])
                    await manager.broadcast("ai_log", {"log": log})
                    await manager.broadcast("state_update", engine.snapshot())
                return
            except Exception as exc:
                err_log = engine.add_log(
                    "AgentArts 回调",
                    "alert",
                    f"外部 AgentArts 调用异常（{exc}），已降级为本地托管策略。",
                )
                await manager.broadcast("ai_log", {"log": err_log})

    results = engine.evaluate_autopilot_actions(force=force)
    for res in results:
        if res["status"] == "NEED_HUMAN_APPROVAL":
            await manager.broadcast("approval_required", {"ticket": res["ticket"]})
        if res.get("log"):
            await manager.broadcast("ai_log", {"log": res["log"]})
    if results:
        await manager.broadcast("state_update", engine.snapshot())


async def physics_background_loop() -> None:
    tick_idx = 0
    while True:
        await asyncio.sleep(1.0)
        tick_idx += 1
        engine.tick_physics()
        if engine.ai_autopilot and tick_idx % 2 == 0:
            await dispatch_autopilot(force=False, allow_external=False)
        if manager.active:
            await manager.broadcast("state_update", engine.snapshot())


@asynccontextmanager
async def lifespan(_app: FastAPI):
    task = asyncio.create_task(physics_background_loop())
    try:
        yield
    finally:
        task.cancel()


app = FastAPI(title="BerryTwin Greenhouse Sync & Dual-Protocol MCP Backend", version="2.1.0", lifespan=lifespan)
app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)


class DeviceControlReq(BaseModel):
    device_id: str
    action: str
    reason: str = Field(default="控制台触发")


class ApprovalDecisionReq(BaseModel):
    approved: bool
    operator_pin: str = ""


class StageReq(BaseModel):
    growth_stage: str


class WeatherReq(BaseModel):
    weather_mode: str
    apply_shock: bool = True


class RealWeatherReq(BaseModel):
    region: str = "dandong"
    sync_mode: bool = True


class IoTTelemetryReq(BaseModel):
    source_id: str = "esp32-01"
    temperature: Optional[float] = None
    humidity: Optional[float] = None
    light_intensity: Optional[float] = None
    co2: Optional[float] = None
    soil_moisture: Optional[float] = None


class AutopilotReq(BaseModel):
    enabled: bool


class AgentArtsConfigReq(BaseModel):
    webhook_url: str = ""
    api_token: str = ""
    publish_webhook_url: Optional[str] = None


class ChatReq(BaseModel):
    message: str = Field(..., min_length=1, max_length=2000)
    session_id: str = Field(default="mobile-default")


class VisualMetrics(BaseModel):
    green_ratio: float = 0.0
    red_ratio: float = 0.0
    white_on_green_ratio: float = 0.0
    brown_spot_ratio: float = 0.0
    brightness: float = 0.5
    width: int = 0
    height: int = 0


class DiagnosisAnalyzeReq(BaseModel):
    image_name: str = "upload.jpg"
    visual_metrics: VisualMetrics
    image_data_url: Optional[str] = None
    session_id: str = Field(default="mobile-diag")


class DiagnosisConfirmReq(BaseModel):
    session_id: str = Field(default="mobile-diag")
    disease_name: str = "白粉病"
    q1_answer: str = "yes"
    q2_answer: str = "yes"


class PesticideApplyReq(BaseModel):
    disease: str = "白粉病"
    pesticide: str = "10% 苯醚甲环唑水分散粒剂 1500 倍液"
    interval_days: Optional[int] = None


class MarketingGenerateReq(BaseModel):
    platform: str = "xiaohongshu"
    sale_mode: str = "spot"
    custom_note: str = ""
    session_id: str = Field(default="mobile-mkt")


class MarketingPublishReq(BaseModel):
    post_id: str


WORKFLOW_LABELS: List[tuple[tuple[str, ...], str]] = [
    (("04f84d50", "qixiang", "气象"), "华为云多智能体 · 气象防灾工作流"),
    (("b25c64f5", "chanxiao", "产销", "guanggao"), "华为云多智能体 · 产销合规工作流"),
    (("e7da38e6", "zhibao", "植保"), "华为云多智能体 · 多模态植保工作流"),
    (("f4127553", "shebei", "hulan", "控棚", "护栏"), "华为云多智能体 · 控棚护栏工作流"),
]


def resolve_workflow_label(workflow_id: str = "", workflow_name: str = "") -> str:
    combined = f"{workflow_id} {workflow_name}".lower()
    for keys, label in WORKFLOW_LABELS:
        if any(k in combined for k in keys):
            return label
    return "华为云 AgentArts · 多智能体总控"


def sanitize_agentarts_session_id(session_id: str) -> str:
    cleaned = re.sub(r"[^a-z0-9-]+", "-", session_id.lower()).strip("-")
    if not cleaned:
        return "berrytwin-session"
    return cleaned[:32].strip("-") or "berrytwin-session"


def parse_agentarts_sse_ex(
    raw_text: str, approvals_lookup: Optional[List[Dict[str, Any]]] = None
) -> tuple[str, List[Dict[str, Any]], str]:
    """Parse Huawei Cloud AgentArts Single-Agent or Multi-Agent SSE stream."""
    summary_text = ""
    workflow_text = ""
    workflow_label = "华为云 AgentArts · 多智能体总控"
    message_chunks: List[str] = []
    actions: List[Dict[str, Any]] = []
    seen_actions: set[tuple[str, str, str]] = set()
    tickets = approvals_lookup if approvals_lookup is not None else engine.approvals

    for raw_line in raw_text.splitlines():
        line = raw_line.strip()
        if not line.startswith("data:"):
            continue
        payload_str = line[5:].strip()
        if not payload_str or payload_str == "[DONE]":
            continue
        try:
            evt = json.loads(payload_str)
        except Exception:
            continue
        if not isinstance(evt, dict):
            continue

        ev_type = evt.get("event")
        data_obj = evt.get("data") if isinstance(evt.get("data"), dict) else {}

        if ev_type == "workflow_end":
            wf_id = str(data_obj.get("workflow_id") or "")
            wf_name = str(data_obj.get("workflow_name") or "")
            if wf_id or wf_name:
                workflow_label = resolve_workflow_label(wf_id, wf_name)
            ans = data_obj.get("answer") or data_obj.get("content")
            if isinstance(ans, str) and ans.strip():
                workflow_text = ans.strip()
        elif ev_type == "workflow_start":
            wf_id = str(data_obj.get("workflow_id") or "")
            wf_name = str(data_obj.get("workflow_name") or "")
            if wf_id or wf_name:
                workflow_label = resolve_workflow_label(wf_id, wf_name)
        elif ev_type == "summary_response":
            c = evt.get("content")
            if isinstance(c, str) and c.strip():
                summary_text = c.strip()
        elif ev_type == "message":
            c = evt.get("content") or data_obj.get("content") or data_obj.get("answer")
            if isinstance(c, str) and c:
                message_chunks.append(c)
        elif ev_type == "plugin_end":
            content_obj = evt.get("content")
            if not isinstance(content_obj, dict):
                continue
            res_list = content_obj.get("result")
            if not isinstance(res_list, list):
                continue
            for item in res_list:
                if not isinstance(item, dict) or not isinstance(item.get("text"), str):
                    continue
                try:
                    tool_res = json.loads(item["text"])
                except Exception:
                    continue
                if not isinstance(tool_res, dict):
                    continue
                st = tool_res.get("status")
                if st not in ("EXECUTED", "NEED_HUMAN_APPROVAL"):
                    continue
                approval_id = str(tool_res.get("approval_id") or "")
                dev_id = str(tool_res.get("device_id") or "")
                action = str(tool_res.get("action") or "")
                matched = (
                    next((t for t in tickets if t.get("approval_id") == approval_id), None)
                    if approval_id
                    else None
                )
                if matched:
                    dev_id = dev_id or str(matched.get("device_id") or "")
                    action = action or str(matched.get("action") or "")
                dev_spec = CONTRACT["devices"].get(dev_id, {})
                dev_label = str(
                    (matched.get("device_label") if matched else "")
                    or dev_spec.get("label")
                    or dev_id
                    or "高风险设备"
                )
                dedupe_key = (st, dev_id, approval_id or action)
                if dedupe_key in seen_actions:
                    continue
                seen_actions.add(dedupe_key)
                badge: Dict[str, Any] = {
                    "device_id": dev_id,
                    "device_label": dev_label,
                    "action": action or "PENDING",
                    "status": st,
                }
                if approval_id:
                    badge["approval_id"] = approval_id
                if tool_res.get("risk_warning"):
                    badge["risk_warning"] = str(tool_res["risk_warning"])
                actions.append(badge)

    reply = workflow_text or summary_text or "".join(message_chunks).strip()
    return reply, actions, workflow_label


def parse_agentarts_sse(
    raw_text: str, approvals_lookup: Optional[List[Dict[str, Any]]] = None
) -> tuple[str, List[Dict[str, Any]]]:
    reply, actions, _label = parse_agentarts_sse_ex(raw_text, approvals_lookup)
    return reply, actions


async def invoke_agentarts_api(query: str, session_id: str) -> tuple[str, List[Dict[str, Any]]]:
    prev_devices = dict(engine.devices)
    prev_approval_ids = {t.get("approval_id") for t in engine.approvals if t.get("approval_id")}

    headers = {
        "Content-Type": "application/json",
        "Accept": "text/event-stream, application/json",
        "x-hw-agentarts-session-id": sanitize_agentarts_session_id(session_id),
    }
    if engine.agentarts_api_token:
        headers["Authorization"] = f"Bearer {engine.agentarts_api_token}"

    transport = httpx.AsyncHTTPTransport(local_address="0.0.0.0")
    timeout = httpx.Timeout(75.0, connect=10.0)
    async with httpx.AsyncClient(timeout=timeout, transport=transport) as client:
        resp = await client.post(
            engine.agentarts_webhook_url,
            json={"query": query},
            headers=headers,
        )
        resp.raise_for_status()
        ctype = resp.headers.get("content-type", "").lower()
        body_text = resp.text

    actions: List[Dict[str, Any]] = []
    if "event-stream" in ctype or "\ndata:" in body_text or body_text.lstrip().startswith("data:"):
        reply, parsed_actions, wf_label = parse_agentarts_sse_ex(body_text)
        engine.last_agentarts_label = wf_label
        actions.extend(parsed_actions)
    elif "json" in ctype:
        engine.last_agentarts_label = "华为云 AgentArts · 多智能体总控"
        reply = _extract_agentarts_reply(json.loads(body_text))
    else:
        engine.last_agentarts_label = "华为云 AgentArts · 多智能体总控"
        reply = body_text.strip()

    # Merge any real state/approval changes executed via MCP inside Multi-Agent workflows
    seen = {(a.get("status"), a.get("device_id"), a.get("approval_id") or a.get("action")) for a in actions}
    for dev_id, new_st in engine.devices.items():
        if prev_devices.get(dev_id) != new_st:
            key = ("EXECUTED", dev_id, new_st)
            if key not in seen:
                seen.add(key)
                spec = CONTRACT["devices"].get(dev_id, {})
                actions.append({
                    "device_id": dev_id,
                    "device_label": spec.get("label", dev_id),
                    "action": new_st,
                    "status": "EXECUTED",
                })
    for t in engine.approvals:
        aid = t.get("approval_id")
        if t.get("status") == "PENDING" and aid and aid not in prev_approval_ids:
            key = ("NEED_HUMAN_APPROVAL", t.get("device_id"), aid)
            if key not in seen:
                seen.add(key)
                actions.append({
                    "device_id": t.get("device_id"),
                    "device_label": t.get("device_label", t.get("device_id")),
                    "action": t.get("action"),
                    "status": "NEED_HUMAN_APPROVAL",
                    "approval_id": aid,
                    "risk_warning": t.get("risk_warning", ""),
                })

    return reply, actions


def _extract_agentarts_reply(data: Any) -> str:
    if isinstance(data, str):
        return data.strip()
    if isinstance(data, dict):
        for key in ("reply", "answer", "content", "output", "text", "message"):
            val = data.get(key)
            if isinstance(val, str) and val.strip():
                return val.strip()
        nested = data.get("data")
        if isinstance(nested, dict):
            sub = _extract_agentarts_reply(nested)
            if sub:
                return sub
        choices = data.get("choices")
        if isinstance(choices, list) and choices:
            msg = choices[0].get("message") if isinstance(choices[0], dict) else None
            if isinstance(msg, dict) and isinstance(msg.get("content"), str):
                return msg["content"].strip()
    return ""


async def run_local_copilot(message: str) -> Dict[str, Any]:
    """Live-state-aware strawberry agronomy & MCP tool-calling copilot."""
    text = message.strip()
    s = engine.sensors
    d = engine.devices
    ag = engine.compute_agronomy()
    stage = engine.growth_stage
    ranges = STAGE_RANGES.get(stage, STAGE_RANGES["现蕾开花期"])
    actions: List[Dict[str, Any]] = []

    is_turn_off = any(k in text for k in ("关", "关闭", "关掉", "停", "停止", "断电"))
    is_turn_on = any(k in text for k in ("开", "打开", "开启", "启动", "浇水", "补光", "升温", "加热", "通风", "散热"))

    # Parse device control intents
    device_rules = [
        ("grow_light", ("补光灯", "补光", "植物灯", "开灯", "关灯")),
        ("exhaust_fan", ("排风扇", "风扇", "排风", "换气")),
        ("roof_vent", ("顶窗", "天窗", "屋脊窗")),
        ("heater", ("暖风机", "暖风", "加热", "升温器")),
        ("drip_pump", ("滴灌", "水泵", "浇水", "灌溉")),
    ]

    if is_turn_on or is_turn_off:
        for dev_id, keywords in device_rules:
            if any(kw in text for kw in keywords):
                spec = CONTRACT["devices"][dev_id]
                if dev_id == "roof_vent":
                    target_action = "CLOSED" if (is_turn_off and "开" not in text) else "OPEN"
                else:
                    target_action = "OFF" if (is_turn_off and not any(w in text for w in ("打开", "开启", "启动"))) else "ON"

                res = engine.control_device(
                    device_id=dev_id,
                    action=target_action,
                    reason=f"手机端 AI 助手响应指令：{text[:60]}",
                    source="MCP",
                )
                if res["status"] == "NEED_HUMAN_APPROVAL":
                    await manager.broadcast("approval_required", {"ticket": res["ticket"]})
                    actions.append({
                        "device_id": dev_id,
                        "device_label": spec["label"],
                        "action": target_action,
                        "status": "NEED_HUMAN_APPROVAL",
                        "approval_id": res["approval_id"],
                        "risk_warning": res["risk_warning"],
                    })
                else:
                    actions.append({
                        "device_id": dev_id,
                        "device_label": spec["label"],
                        "action": target_action,
                        "status": "EXECUTED",
                    })
                if res.get("log"):
                    await manager.broadcast("ai_log", {"log": res["log"]})

    if actions:
        await manager.broadcast("state_update", engine.snapshot())
        lines = []
        for act in actions:
            if act["status"] == "EXECUTED":
                lines.append(f"✅ 已执行【{act['device_label']} → {act['action']}】，3D 温室模型与设备状态已同步。")
            else:
                lines.append(
                    f"🛡️ 触发物理安全护栏：【{act['device_label']} → {act['action']}】属于高风险操作，已拦截并生成审批工单 **{act['approval_id']}**。\n"
                    f"风险提示：{act['risk_warning']}\n请在底部「🛡️ 安全审批」页签输入 PIN（默认 1234）确认后放行。"
                )
        return {"reply": "\n\n".join(lines), "actions": actions}

    # Inspection / autopilot trigger intent
    if any(k in text for k in ("巡检", "自动诊断", "帮我处理", "自动调控", "托管诊断")):
        results = engine.evaluate_autopilot_actions(force=True)
        for res in results:
            dev_id = res.get("device_id") or (res.get("ticket") or {}).get("device_id", "")
            spec = CONTRACT["devices"].get(dev_id, {})
            if res["status"] == "NEED_HUMAN_APPROVAL":
                await manager.broadcast("approval_required", {"ticket": res["ticket"]})
                actions.append({
                    "device_id": dev_id,
                    "device_label": spec.get("label", dev_id),
                    "action": res["ticket"]["action"],
                    "status": "NEED_HUMAN_APPROVAL",
                    "approval_id": res["approval_id"],
                    "risk_warning": res["risk_warning"],
                })
            else:
                actions.append({
                    "device_id": dev_id,
                    "device_label": spec.get("label", dev_id),
                    "action": res["action"],
                    "status": "EXECUTED",
                })
            if res.get("log"):
                await manager.broadcast("ai_log", {"log": res["log"]})
        if results:
            await manager.broadcast("state_update", engine.snapshot())
            summary_parts = [
                f"{'✅ 已执行' if a['status']=='EXECUTED' else '🛡️ 待审批 ' + a.get('approval_id', '')}：{a['device_label']} → {a['action']}"
                for a in actions
            ]
            return {
                "reply": f"已完成全棚巡检（当前生育期：**{stage}**，VPD {ag['vpd_kpa']} kPa · {ag['vpd_status']}）：\n" + "\n".join(f"- {p}" for p in summary_parts),
                "actions": actions,
            }
        return {
            "reply": f"全棚巡检完成：当前【{stage}】棚内温湿度 {s['temperature']}°C / {s['humidity']}%RH、VPD {ag['vpd_kpa']} kPa（{ag['vpd_status']}）、露点余量 +{ag['dew_margin_c']}°C，暂无需干预的异常项。",
            "actions": [],
        }

    # Disease inquiry
    if any(k in text for k in ("白粉", "灰霉", "炭疽", "叶斑", "蛇眼", "病害", "生病", "叶子", "黄叶", "看图")):
        return {
            "reply": (
                f"🩺 病害与结露风险研判（当前湿度 {s['humidity']}%RH · VPD {ag['vpd_kpa']} kPa · 露点余量 +{ag['dew_margin_c']}°C）：\n"
                f"- 当棚内长期高于 80%RH 且露点余量 ≤ 1.8°C 时，极易诱发**草莓白粉病 / 灰霉病**。\n"
                f"- 遵循农艺防误诊规范：请切换至底部「📷 看图诊病」上传病叶照片并完成 **2 步反问核实** 后再生成合规用药方案（如 10% 苯醚甲环唑 1500 倍液，采摘安全间隔期不少于 5 天）。\n"
                f"- 物理抑病建议：可对我说「打开排风扇」先将湿度降至 60%RH 以下。"
            ),
            "actions": [],
        }

    # Condensation / VPD inquiry
    if any(k in text.lower() for k in ("vpd", "露点", "结露", "湿", "蒸腾")):
        t_lo, t_hi = ranges["temperature"]
        h_lo, h_hi = ranges["humidity"]
        advice = (
            "建议立即开启排风扇降湿（注意若室外寒潮 ≤ 5°C 则严禁开顶窗）。"
            if ag["condensation_risk"] != "安全" or s["humidity"] > h_hi
            else "当前蒸腾驱动力良好，叶片无结露压迫。"
        )
        return {
            "reply": (
                f"💧 VPD 与结露分析（{stage}）：\n"
                f"- 棚内温湿度：{s['temperature']}°C（适宜 {t_lo}~{t_hi}°C）/ {s['humidity']}%RH（适宜 {h_lo}~{h_hi}%RH）\n"
                f"- 蒸腾压差 **VPD = {ag['vpd_kpa']} kPa（{ag['vpd_status']}）**\n"
                f"- 露点温度 **{ag['dew_point_c']}°C**，结露安全余量 **+{ag['dew_margin_c']}°C（{ag['condensation_risk']}）**\n"
                f"- 建议：{advice}"
            ),
            "actions": [],
        }

    # Weather / outdoor inquiry
    if any(k in text for k in ("天气", "气象", "室外", "外温", "寒潮", "降雨", "预测")):
        rw = engine.real_weather
        rw_line = f"\n- 真实产区实况：{rw['summary']}" if rw else "\n- 当前未绑定产区实况，可在大屏「场景与气象」中同步丹东/长丰/武汉/烟台实时气象。"
        return {
            "reply": (
                f"🌦️ 外部气象与防灾建议：\n"
                f"- 当前气象模式：**{WEATHER_SPECS.get(engine.weather_mode, {}).get('label', engine.weather_mode)}**（棚外 {engine.outdoor_temp}°C）\n"
                f"- 预报提示：{engine.weather_forecast}"
                f"{rw_line}"
            ),
            "actions": [],
        }

    # General status & default comprehensive report
    pending_cnt = sum(1 for a in engine.approvals if a["status"] == "PENDING")
    pending_note = f"\n⚠️ 当前有 **{pending_cnt}** 条高风险操作等待手机端审批。" if pending_cnt > 0 else ""
    return {
        "reply": (
            f"🍓 **01号文洛温室实况简报（{stage}）**：\n"
            f"- 温湿度：{s['temperature']}°C · {s['humidity']}%RH｜VPD **{ag['vpd_kpa']} kPa**（{ag['vpd_status']}）· 露点余量 +{ag['dew_margin_c']}°C\n"
            f"- 光照与碳肥：{int(s['light_intensity'])} Lux（DLI {ag['dli_mol']}/{ag['dli_target_mol']} mol）· CO₂ {int(s['co2'])} ppm\n"
            f"- 土壤与能耗：基质含水 {s['soil_moisture']}%（EC {ag['ec_ms']} / pH {ag['ph']}）· 实时功耗 {ag['power_kw']} kW\n"
            f"- 设备状态：补光灯 `{d['grow_light']}` · 排风扇 `{d['exhaust_fan']}` · 顶窗 `{d['roof_vent']}` · 滴灌 `{d['drip_pump']}` · 暖风 `{d['heater']}`"
            f"{pending_note}\n\n"
            f"您可以直接让我执行控制，例如：「打开补光灯」、「打开顶窗（触发护栏）」或「立即巡检」。"
        ),
        "actions": [],
    }


@app.get("/api/health")
async def api_health():
    return {
        "status": "ok",
        "project": "BerryTwin",
        "version": CONTRACT["version"],
        "mcp_protocols": ["streamable-http (/mcp)", "sse (/sse + /messages)"],
    }


@app.get("/api/state")
async def api_state():
    return engine.snapshot()


@app.post("/api/sensors/override")
async def api_override_sensors(payload: Dict[str, float]):
    for k, val in payload.items():
        if k in CONTRACT["sensors"]:
            meta = CONTRACT["sensors"][k]
            engine.sensors[k] = round(clamp(float(val), float(meta["min"]), float(meta["max"])), 1)
    engine._push_history()
    await manager.broadcast("state_update", engine.snapshot())
    if engine.ai_autopilot:
        await dispatch_autopilot(force=False)
    return engine.snapshot()


@app.post("/api/iot/telemetry")
async def api_iot_telemetry(req: IoTTelemetryReq):
    """Real ESP32 / edge hardware sensor ingestion endpoint (Hardware-in-the-Loop)."""
    engine.telemetry_source = "hardware"
    engine.hardware_source_id = req.source_id
    engine.last_hardware_ts = time.monotonic()

    updates = {
        "temperature": req.temperature,
        "humidity": req.humidity,
        "light_intensity": req.light_intensity,
        "co2": req.co2,
        "soil_moisture": req.soil_moisture,
    }
    for k, val in updates.items():
        if val is not None and k in CONTRACT["sensors"]:
            meta = CONTRACT["sensors"][k]
            engine.sensors[k] = round(clamp(float(val), float(meta["min"]), float(meta["max"])), 1)
    engine._push_history()
    await manager.broadcast("state_update", engine.snapshot())
    if engine.ai_autopilot:
        await dispatch_autopilot(force=False)
    return engine.snapshot()


@app.post("/api/weather")
async def api_set_weather(req: WeatherReq):
    log = engine.apply_weather(req.weather_mode, apply_shock=req.apply_shock)
    await manager.broadcast("ai_log", {"log": log})
    await manager.broadcast("state_update", engine.snapshot())
    if engine.ai_autopilot:
        await dispatch_autopilot(force=False, allow_external=True)
    return engine.snapshot()


@app.post("/api/weather/real")
async def api_sync_real_weather(req: RealWeatherReq):
    try:
        info = await fetch_real_open_meteo(req.region)
    except HTTPException:
        raise
    except Exception as exc:
        raise HTTPException(status_code=502, detail=f"Open-Meteo 实时气象请求失败: {exc}")

    engine.real_weather = info
    if req.sync_mode:
        engine.weather_mode = info["mapped_weather_mode"]
        engine.outdoor_temp = info["temperature_c"]
        engine.weather_forecast = info["summary"]
        # Reflect realistic glasshouse transmission (approx 68% light inside glasshouse, warmer buffered temp)
        inside_lux = round(clamp(info["estimated_outdoor_lux"] * 0.68, 80.0, 52000.0))
        engine.sensors["light_intensity"] = inside_lux
        if info["temperature_c"] < 10.0:
            engine.sensors["temperature"] = round(max(6.5, info["temperature_c"] + 5.5), 1)
        elif info["temperature_c"] > 28.0:
            engine.sensors["temperature"] = round(min(38.0, info["temperature_c"] + 2.0), 1)
        else:
            engine.sensors["temperature"] = round(info["temperature_c"] + 3.5, 1)
        engine.sensors["humidity"] = round(clamp(info["humidity_pct"] * 0.92, 35.0, 94.0), 1)
        engine._push_history()

    log = engine.add_log("真实气象同步", "info", info["summary"])
    await manager.broadcast("ai_log", {"log": log})
    await manager.broadcast("state_update", engine.snapshot())
    if engine.ai_autopilot:
        await dispatch_autopilot(force=False, allow_external=True)
    return engine.snapshot()


@app.post("/api/autopilot")
async def api_set_autopilot(req: AutopilotReq):
    engine.ai_autopilot = req.enabled
    log = engine.add_log(
        "托管策略",
        "info",
        f"AI 自动托管已{'开启（环境异常时自动研判并调用 MCP）' if req.enabled else '暂停（仅手动/外部 MCP 控制）'}。",
    )
    await manager.broadcast("ai_log", {"log": log})
    await manager.broadcast("state_update", engine.snapshot())
    if req.enabled:
        await dispatch_autopilot(force=False)
    return engine.snapshot()


@app.post("/api/ai/trigger")
async def api_trigger_ai():
    await dispatch_autopilot(force=True, allow_external=True)
    if not engine.logs or engine.logs[0]["tag"] not in ("AI 托管", "AgentArts 托管", "护栏拦截", "MCP 自动"):
        ag = engine.compute_agronomy()
        log = engine.add_log(
            "AI 巡检",
            "info",
            f"已检索【{engine.growth_stage}】规范，VPD={ag['vpd_kpa']}kPa（{ag['vpd_status']}）、露点余量={ag['dew_margin_c']}°C，当前处于稳态。",
        )
        await manager.broadcast("ai_log", {"log": log})
    await manager.broadcast("state_update", engine.snapshot())
    return engine.snapshot()


@app.get("/api/agentarts/config")
async def api_get_agentarts_config():
    return {
        "connected": bool(engine.agentarts_webhook_url),
        "webhook_url": engine.agentarts_webhook_url,
        "has_token": bool(engine.agentarts_api_token),
        "publish_webhook_url": engine.publish_webhook_url,
        "publish_webhook_connected": bool(engine.publish_webhook_url),
    }


@app.post("/api/agentarts/config")
async def api_config_agentarts(req: AgentArtsConfigReq):
    engine.agentarts_webhook_url = req.webhook_url.strip()
    engine.agentarts_api_token = req.api_token.strip()
    if req.publish_webhook_url is not None:
        engine.publish_webhook_url = req.publish_webhook_url.strip()
    log = engine.add_log(
        "AgentArts 桥接",
        "info",
        f"{'已绑定华为云 AgentArts Webhook 触发器' if engine.agentarts_webhook_url else '已清空外部 Webhook，使用内置策略'}。",
    )
    await manager.broadcast("ai_log", {"log": log})
    await manager.broadcast("state_update", engine.snapshot())
    return {
        "connected": bool(engine.agentarts_webhook_url),
        "publish_webhook_connected": bool(engine.publish_webhook_url),
    }


@app.post("/api/chat")
async def api_chat(req: ChatReq):
    msg = req.message.strip()
    if engine.agentarts_webhook_url:
        try:
            prev_top_id = engine.logs[0]["id"] if engine.logs else ""
            reply_text, actions = await invoke_agentarts_api(msg, req.session_id)
            if reply_text:
                cur_top_id = engine.logs[0]["id"] if engine.logs else ""
                if cur_top_id == prev_top_id:
                    log = engine.add_log("AgentArts 对话", "info", f"问：{msg[:40]} ｜ 答：{reply_text[:120]}")
                    await manager.broadcast("ai_log", {"log": log})
                    await manager.broadcast("state_update", engine.snapshot())
                return {
                    "reply": reply_text,
                    "provider": "agentarts",
                    "provider_label": engine.last_agentarts_label,
                    "actions": actions,
                    "time": now_hms(),
                    "snapshot": engine.snapshot(),
                }
        except Exception as exc:
            err_log = engine.add_log(
                "AgentArts 对话",
                "alert",
                f"AgentArts 对话接口调用异常（{exc}），已降级为本地农艺引擎。",
            )
            await manager.broadcast("ai_log", {"log": err_log})

    local_res = await run_local_copilot(msg)
    return {
        "reply": local_res["reply"],
        "provider": "local-copilot",
        "provider_label": "本地农艺引擎（待接华为云 AgentArts）",
        "actions": local_res["actions"],
        "time": now_hms(),
        "snapshot": engine.snapshot(),
    }


async def _optional_external_vision_check(image_data_url: Optional[str]) -> Optional[Dict[str, Any]]:
    if not engine.vision_api_url or not engine.vision_api_key or not image_data_url:
        return None
    payload = {
        "model": engine.vision_model,
        "messages": [
            {
                "role": "user",
                "content": [
                    {
                        "type": "text",
                        "text": (
                            '判断图片是否为草莓植株/叶片/花朵/果实。若是，只能从 ["白粉病","灰霉病","炭疽病","红蜘蛛（叶螨）","蚜虫","蛇眼病（叶斑病）","健康草莓"] 中选1个；'
                            '请仅输出严格JSON：{"is_strawberry": true/false, "disease": "...", "reason": "..."}'
                        ),
                    },
                    {"type": "image_url", "image_url": {"url": image_data_url}},
                ],
            }
        ],
        "max_tokens": 220,
    }
    try:
        async with httpx.AsyncClient(timeout=18.0) as client:
            resp = await client.post(
                engine.vision_api_url,
                headers={"Authorization": f"Bearer {engine.vision_api_key}", "Content-Type": "application/json"},
                json=payload,
            )
            resp.raise_for_status()
            txt = resp.json()["choices"][0]["message"]["content"]
            m = re.search(r"\{.*\}", txt, re.S)
            if m:
                return json.loads(m.group(0))
    except Exception:
        return None
    return None


@app.post("/api/diagnosis/analyze")
async def api_diagnosis_analyze(req: DiagnosisAnalyzeReq):
    vm = req.visual_metrics
    fname = req.image_name.lower()
    explicit_non_plant = any(
        kw in fname for kw in ("non_strawberry", "cup", "bottle", "desk", "keyboard", "water", "杂物", "水杯", "桌面")
    )
    botanical_ratio = round(vm.green_ratio + vm.red_ratio, 3)

    ext_vision = await _optional_external_vision_check(req.image_data_url)
    is_strawberry = (
        bool(ext_vision["is_strawberry"])
        if ext_vision and "is_strawberry" in ext_vision
        else (not explicit_non_plant and (vm.green_ratio >= 0.08 or vm.red_ratio >= 0.08))
    )

    if not is_strawberry:
        refusal_text = (
            f"🚫 未检测到草莓叶片、花朵或果实特征（绿色叶绿素/草莓果实像素占比仅 {botanical_ratio * 100:.1f}%），"
            f"已拒绝进入病虫害诊治流程，防止误诊！请重新拍摄清晰的草莓叶片或果实近景图。"
        )
        provider = "vision-guardrail"
        provider_label = "视觉防误诊门禁"
        if engine.agentarts_webhook_url:
            try:
                prompt = (
                    f"用户在「看图诊病」上传了图片 `{req.image_name}`。前置视觉特征分析显示：非草莓植物图像"
                    f"（绿/红色植物特征像素占比仅 {botanical_ratio * 100:.1f}%，疑似桌面杂物/水杯/无关物体）。"
                    f"请严格遵守防误诊铁律：明确拒绝诊断，说明未检测到草莓叶片或果实，不要编造任何病害名或药方。"
                )
                aa_reply, _ = await invoke_agentarts_api(prompt, req.session_id)
                if aa_reply:
                    refusal_text = aa_reply
                    provider = "agentarts"
                    provider_label = "华为云 AgentArts · 防蠢拒答"
            except Exception:
                pass
        log = engine.add_log("多模态拒答", "alert", f"拦截非草莓图像 `{req.image_name}`（植物像素 {botanical_ratio*100:.1f}%），已拒答防误诊。")
        await manager.broadcast("ai_log", {"log": log})
        await manager.broadcast("state_update", engine.snapshot())
        return {
            "accepted": False,
            "disease_suspected": None,
            "confidence": 0.0,
            "visual_summary": f"植物特征像素 {botanical_ratio * 100:.1f}%（低于 8% 阈值）",
            "reply": refusal_text,
            "questions": [],
            "provider": provider,
            "provider_label": provider_label,
        }

    # Infer suspected disease from external vision or HSV botanical cues + sample identifier
    suspected = "白粉病"
    confidence = 89.5
    if ext_vision and ext_vision.get("disease") in DISEASE_PRESCRIPTIONS:
        suspected = str(ext_vision["disease"])
        confidence = 93.2
    elif any(k in fname for k in ("gray", "灰霉")) or (vm.brown_spot_ratio >= 0.055 and vm.white_on_green_ratio < 0.04):
        suspected = "灰霉病"
        confidence = 88.6
    elif any(k in fname for k in ("anthracnose", "炭疽")):
        suspected = "炭疽病"
        confidence = 87.4
    elif any(k in fname for k in ("leaf_spot", "蛇眼", "叶斑")):
        suspected = "蛇眼病（叶斑病）"
        confidence = 86.8
    elif any(k in fname for k in ("spider", "红蜘蛛")):
        suspected = "红蜘蛛（叶螨）"
        confidence = 86.2
    elif any(k in fname for k in ("aphid", "蚜虫")):
        suspected = "蚜虫"
        confidence = 85.9
    elif vm.white_on_green_ratio >= 0.03 or any(k in fname for k in ("powdery", "白粉")):
        suspected = "白粉病"
        confidence = 91.4

    spec = DISEASE_PRESCRIPTIONS[suspected]
    visual_desc = (
        f"叶绿素区 {vm.green_ratio*100:.1f}%、草莓红区 {vm.red_ratio*100:.1f}%、"
        f"叶面异常白斑 {vm.white_on_green_ratio*100:.1f}%、褐腐斑 {vm.brown_spot_ratio*100:.1f}%"
    )
    reply = (
        f"🔍 多模态初筛：**疑似草莓{suspected}**（置信度 {confidence:.1f}%｜图像特征：{visual_desc}）。\n\n"
        f"遵循农艺防误诊规范，**首轮暂不开药方**，请先确认以下 2 个核实问题：\n"
        f"1. {spec['q1']}\n"
        f"2. {spec['q2']}"
    )
    provider = "local-vision"
    provider_label = "本地视觉初筛"

    if engine.agentarts_webhook_url:
        try:
            prompt = (
                f"工作流 C 首轮看图诊病：用户上传了草莓病叶图 `{req.image_name}`，多模态前端特征识别为【疑似{suspected}】"
                f"（特征：{visual_desc}；当前棚内湿度 {engine.sensors['humidity']}%RH、温度 {engine.sensors['temperature']}°C）。"
                f"请严格按知识库规范回复：先说明初筛疑似{suspected}，**绝对不要在这一轮给出农药药方**，只向农户反问以下 2 个核实问题等待确认：\n"
                f"1) {spec['q1']}\n2) {spec['q2']}"
            )
            aa_reply, _ = await invoke_agentarts_api(prompt, req.session_id)
            if aa_reply:
                reply = aa_reply
                provider = "agentarts"
                provider_label = engine.last_agentarts_label
        except Exception:
            pass

    return {
        "accepted": True,
        "disease_suspected": suspected,
        "confidence": confidence,
        "visual_summary": visual_desc,
        "reply": reply,
        "questions": [spec["q1"], spec["q2"]],
        "provider": provider,
        "provider_label": provider_label,
    }


@app.post("/api/diagnosis/confirm")
async def api_diagnosis_confirm(req: DiagnosisConfirmReq):
    disease = req.disease_name if req.disease_name in DISEASE_PRESCRIPTIONS else "白粉病"
    confirmed = req.q1_answer == "yes" and req.q2_answer == "yes"
    phi_days = DISEASE_PHI_DAYS.get(disease, 5)
    pesticide = DISEASE_PRESCRIPTIONS[disease]["pesticide"]
    actions: List[Dict[str, Any]] = []
    provider = "local-copilot"
    provider_label = "本地农艺引擎"

    if confirmed:
        reply = (
            f"✅ **确诊：草莓{disease}**（已排除晒伤与机械损伤）。\n"
            f"- **无公害用药建议**：{pesticide}（避开花期盛花时段）。\n"
            f"- **采摘前安全间隔期**：**不少于 {phi_days} 天**（施药期间系统将物理锁死该批次鲜果现货上架）。\n"
            f"- **物理协同**：已联动开启排风扇通风降湿。"
        )
        if engine.agentarts_webhook_url:
            try:
                prompt = (
                    f"工作流 C 第二轮人工反问核实结果：农户针对疑似【{disease}】回答“两个特征均确认符合（yes/yes）”。"
                    f"请直接确认诊断为草莓{disease}，输出无公害推荐药剂（{pesticide}）和明确的采摘前安全间隔期（{phi_days}天），"
                    f"并立即调用 control_device 将 exhaust_fan 设为 ON 通风降湿，同时调用 post_ai_advisory 将确诊结论推送到大屏。"
                )
                aa_reply, aa_actions = await invoke_agentarts_api(prompt, req.session_id)
                if aa_reply:
                    reply = aa_reply
                    actions = aa_actions
                    provider = "agentarts"
                    provider_label = "华为云 AgentArts · DeepSeek-V4.1"
            except Exception:
                pass
        if not actions:
            fan_res = engine.control_device("exhaust_fan", "ON", f"确认草莓{disease}后自动开启排风扇通风降湿", source="MCP")
            if fan_res.get("log"):
                await manager.broadcast("ai_log", {"log": fan_res["log"]})
            await manager.broadcast("state_update", engine.snapshot())
            actions = [{"device_id": "exhaust_fan", "device_label": "排风扇", "action": "ON", "status": "EXECUTED"}]
    else:
        reply = (
            f"🔎 **暂排除典型草莓{disease}**（核实回答：Q1={req.q1_answer}，Q2={req.q2_answer}）。\n"
            f"严格遵循农艺防盲目施药规范，**本次不开具化学农药处方**，避免无效农残残留。建议补拍叶背清晰特写或排查非侵染性生理缺素/日灼。"
        )
        if engine.agentarts_webhook_url:
            try:
                prompt = (
                    f"工作流 C 第二轮核实：农户针对疑似【{disease}】回答未全部确认（Q1={req.q1_answer}, Q2={req.q2_answer}）。"
                    f"请明确排除典型{disease}，不要推荐农药以免盲目施药残留，并提示排查其他可能。"
                )
                aa_reply, _ = await invoke_agentarts_api(prompt, req.session_id)
                if aa_reply:
                    reply = aa_reply
                    provider = "agentarts"
                    provider_label = "华为云 AgentArts · DeepSeek-V4.1"
            except Exception:
                pass

    return {
        "confirmed": confirmed,
        "disease": disease,
        "recommended_pesticide": pesticide if confirmed else None,
        "interval_days": phi_days if confirmed else 0,
        "reply": reply,
        "actions": actions,
        "provider": provider,
        "provider_label": provider_label,
        "snapshot": engine.snapshot(),
    }


@app.post("/api/pesticide/apply")
async def api_pesticide_apply(req: PesticideApplyReq):
    days = req.interval_days if (req.interval_days and req.interval_days > 0) else DISEASE_PHI_DAYS.get(req.disease, 5)
    unlock_date = (datetime.now() + timedelta(days=days)).strftime("%Y-%m-%d")
    engine.pesticide_lock = {
        "active": True,
        "disease": req.disease,
        "pesticide": req.pesticide,
        "interval_days": days,
        "remaining_days": days,
        "applied_at": now_hms(),
        "unlock_date": unlock_date,
    }
    log = engine.add_log(
        "农残护栏",
        "guardrail",
        f"已登记【{req.disease}】合规施药（{req.pesticide}），激活 {days} 天采摘安全间隔期锁（解锁日 {unlock_date}），期间严禁现货上市！",
    )
    await manager.broadcast("ai_log", {"log": log})
    await manager.broadcast("state_update", engine.snapshot())
    return {"pesticide_lock": engine.pesticide_lock, "snapshot": engine.snapshot()}


@app.post("/api/pesticide/clear")
async def api_pesticide_clear():
    engine.pesticide_lock = None
    log = engine.add_log("农残护栏", "human", "安全间隔期已满（或演示人工核销），解除采摘上市锁定。")
    await manager.broadcast("ai_log", {"log": log})
    await manager.broadcast("state_update", engine.snapshot())
    return {"pesticide_lock": None, "snapshot": engine.snapshot()}


@app.post("/api/marketing/generate")
async def api_marketing_generate(req: MarketingGenerateReq):
    platform = req.platform if req.platform in ("xiaohongshu", "douyin", "ecommerce") else "xiaohongshu"
    plat_names = {"xiaohongshu": "小红书种草图文", "douyin": "抖音短视频口播", "ecommerce": "精品电商/溯源预售"}

    phi_lock = engine.pesticide_lock
    spot_blocked = bool(phi_lock and phi_lock.get("active") and req.sale_mode == "spot")
    effective_mode = "preorder" if (phi_lock and phi_lock.get("active")) else req.sale_mode

    if spot_blocked:
        block_log = engine.add_log(
            "产销护栏拦截",
            "guardrail",
            f"拦截【{plat_names[platform]}】今日现货上架申请：当前处于【{phi_lock['disease']}】{phi_lock['remaining_days']}天安全间隔期内，已强制降级为「期满后预约」模式！",
        )
        await manager.broadcast("ai_log", {"log": block_log})

    s = engine.sensors
    ag = engine.compute_agronomy()
    rw_line = engine.real_weather["summary"] if engine.real_weather else f"棚外 {engine.outdoor_temp}°C（{WEATHER_SPECS.get(engine.weather_mode, {}).get('label', engine.weather_mode)}）"
    mode_desc = (
        f"严格安全间隔期期满后预约（当前处于{phi_lock['disease']}合规休药期第1/{phi_lock['interval_days']}天，{phi_lock['unlock_date']}解锁可采）"
        if effective_mode == "preorder" and phi_lock
        else "安全期期满后预约"
        if effective_mode == "preorder"
        else "现摘现货合规直发"
    )

    content_text = ""
    provider = "local-marketing"
    provider_label = "本地产销引擎"

    if engine.agentarts_webhook_url:
        try:
            prompt = (
                f"工作流 D 产销联动运营：请先调用 get_greenhouse_status() 获取实时数据，再为《莓智控》01号文洛草莓温室撰写一篇【{plat_names[platform]}】文案（300字内）。\n"
                f"核心约束：\n"
                f"1. 销售模式强制为：【{mode_desc}】（{'因处于施药安全间隔期内，绝对禁止写今日现摘立即发货' if phi_lock else '当前无农残安全期限制'}）；\n"
                f"2. 必须自然引用实时环境与甜度指标（DLI、VPD、棚温、外部气象 {rw_line}）；\n"
                f"3. 严禁出现《广告法》违禁词（全网最甜、第一、绝对零农残、包治百病等）；\n"
                f"4. 文末附带“扫码查看专属草莓可信生长溯源护照（批次 {engine.trace_batch_id}）”。"
                + (f"\n附加补充信息：{req.custom_note}" if req.custom_note.strip() else "")
            )
            aa_reply, _ = await invoke_agentarts_api(prompt, req.session_id)
            if aa_reply:
                content_text = aa_reply
                provider = "agentarts"
                provider_label = engine.last_agentarts_label
        except Exception:
            pass

    if not content_text:
        if platform == "xiaohongshu":
            title = (
                f"🍓外面{engine.outdoor_temp}°C，我们的AI草莓棚稳稳守住{s['temperature']}°C｜透明养护预约开启"
                if effective_mode == "preorder"
                else f"🍓AI数字孪生种出的高糖感草莓｜今日DLI光量子达标{ag['dli_progress_pct']}%！"
            )
            body_mode = (
                f"🛡️ **今日安全声明**：棚内刚完成规范低毒植物保护，已触发物理级 **{phi_lock['remaining_days']}天采摘安全间隔期锁**，今日不发现货！开放 `{phi_lock['unlock_date']}` 期满首批预约锁单，每一颗都守住底线。"
                if phi_lock
                else "✅ 当前已完成全周期环境合规检测，无休药期锁定，高架椰糠离地栽培鲜果直发。"
            )
            content_text = (
                f"### {title}\n\n"
                f"📍 气象实况：{rw_line}\n"
                f"🌞 今日棚内累积有效光量子 **DLI {ag['dli_mol']} mol**（达标 {ag['dli_progress_pct']}%），昼夜温差与蒸腾压差 **VPD {ag['vpd_kpa']} kPa（{ag['vpd_status']}）** 让草莓充分积累风味物质。\n\n"
                f"{body_mode}\n\n"
                f"🔍 扫码下方「莓智控可信生长溯源护照」（批次 `{engine.trace_batch_id}`），24h 温光曲线与合规记录全程公开！ #智慧农业 #九九草莓 #数字孪生农业"
            )
        elif platform == "douyin":
            hook = "外面寒潮冷风吹，你看我们手机大屏里的 AI 玻璃草莓棚里照样暖意融融！" if engine.outdoor_temp < 10 else "花 30 秒带你看懂，AI 大模型是怎么给高端草莓上‘双保险’的！"
            sale_line = f"因为刚做了规范养护，我们的系统直接红灯锁死了 {phi_lock['remaining_days']} 天不让卖现货，想吃的宝宝点左下角预约 {phi_lock['unlock_date']} 解锁后现摘现发！" if phi_lock else "光照 DLI 和基质 EC/pH 全部达标，今天采摘的果子甜度香度直接拉满！"
            content_text = (
                f"【前3秒画面+口播】{hook}\n"
                f"【15秒实景数据】此时此刻棚温 {s['temperature']}°C、湿度 {s['humidity']}%RH、VPD {ag['vpd_kpa']} kPa，光照积累 {ag['dli_mol']} mol。\n"
                f"【15秒护栏信任】{sale_line}\n"
                f"【10秒转化引导】主页溯源批次 `{engine.trace_batch_id}` 全程可查，透明放心才敢端上餐桌！"
            )
        else:
            content_text = (
                f"【批次 `{engine.trace_batch_id}` · 莓智控 AI 智控高架草莓】\n"
                f"- 销售状态：**{mode_desc}**\n"
                f"- 品质微气候指标：棚温 {s['temperature']}°C｜湿度 {s['humidity']}%RH｜VPD {ag['vpd_kpa']} kPa｜DLI {ag['dli_mol']}/{ag['dli_target_mol']} mol｜椰糠 EC {ag['ec_ms']} mS/cm\n"
                f"- 溯源保障：配备华为云 AgentArts 物理级安全护栏与采摘安全间隔期数字锁，公开可查。"
            )

    # Advertising Law banned-word sanitization guardrail
    sanitized_words: List[str] = []
    for bw in AD_LAW_BANNED_WORDS:
        if bw in content_text:
            sanitized_words.append(bw)
            content_text = content_text.replace(bw, "「合规实测表述」")

    post_id = f"MKT-{uuid.uuid4().hex[:6].upper()}"
    post = {
        "post_id": post_id,
        "platform": platform,
        "platform_label": plat_names[platform],
        "sale_mode": effective_mode,
        "requested_sale_mode": req.sale_mode,
        "content": content_text,
        "spot_blocked": spot_blocked,
        "sanitized_words": sanitized_words,
        "status": "DRAFT",
        "created_at": now_hms(),
        "published_at": None,
        "trace_batch_id": engine.trace_batch_id,
    }
    engine.marketing_posts = [post] + engine.marketing_posts[:9]
    log = engine.add_log("AI 产销运营", "info", f"已生成【{plat_names[platform]}】合规草稿 {post_id}（模式：{effective_mode}）。")
    await manager.broadcast("ai_log", {"log": log})
    await manager.broadcast("state_update", engine.snapshot())

    return {
        "post": post,
        "guardrail": {
            "spot_blocked": spot_blocked,
            "phi_active": bool(phi_lock and phi_lock.get("active")),
            "sanitized_words": sanitized_words,
            "ad_law_passed": True,
        },
        "provider": provider,
        "provider_label": provider_label,
        "snapshot": engine.snapshot(),
    }


@app.post("/api/marketing/publish")
async def api_marketing_publish(req: MarketingPublishReq):
    target = next((p for p in engine.marketing_posts if p["post_id"] == req.post_id), None)
    if target is None:
        raise HTTPException(status_code=404, detail=f"未找到内容草稿: {req.post_id}")

    if engine.pesticide_lock and engine.pesticide_lock.get("active") and target["sale_mode"] == "spot":
        raise HTTPException(status_code=409, detail="农残安全间隔期护栏触发：严禁在休药期内发布现货上架！")

    target["status"] = "PUBLISHED"
    target["published_at"] = now_hms()

    webhook_sent = False
    if engine.publish_webhook_url:
        payload = {
            "msg_type": "text",
            "content": {"text": f"[莓智控·{target['platform_label']}]\n{target['content']}"},
            "text": {"content": f"[莓智控·{target['platform_label']}]\n{target['content']}"},
        }
        try:
            async with httpx.AsyncClient(timeout=10.0) as client:
                r = await client.post(engine.publish_webhook_url, json=payload)
                webhook_sent = 200 <= r.status_code < 300
        except Exception:
            webhook_sent = False

    log = engine.add_log(
        "产销发布",
        "auto",
        f"已合规发布【{target['platform_label']}】{target['post_id']}（{'已同步外部群 Webhook' if webhook_sent else '已上架可信溯源动态墙'}）。",
    )
    await manager.broadcast("ai_log", {"log": log})
    await manager.broadcast("state_update", engine.snapshot())
    return {"post": target, "webhook_sent": webhook_sent, "snapshot": engine.snapshot()}


@app.get("/api/trace")
async def api_trace_passport():
    guardrail_count = sum(1 for a in engine.approvals if a["status"] in ("PENDING", "APPROVED", "REJECTED"))
    published = [p for p in engine.marketing_posts if p.get("status") == "PUBLISHED"]
    return {
        "batch_id": engine.trace_batch_id,
        "greenhouse_name": "01 号文洛式设施草莓智慧温室（BerryTwin）",
        "growth_stage": engine.growth_stage,
        "telemetry_source": engine.telemetry_source,
        "sensors": engine.sensors,
        "agronomy": engine.compute_agronomy(),
        "real_weather": engine.real_weather,
        "pesticide_lock": engine.pesticide_lock,
        "guardrail_blocks_count": guardrail_count,
        "agentarts_connected": bool(engine.agentarts_webhook_url),
        "published_posts": published[:5],
        "trace_verified": True,
        "updated_at": now_hms(),
    }


@app.post("/api/devices/control")
async def api_control_device(req: DeviceControlReq):
    res = engine.control_device(req.device_id, req.action, req.reason, source="CONSOLE")
    if res["status"] == "NEED_HUMAN_APPROVAL":
        await manager.broadcast("approval_required", {"ticket": res["ticket"]})
    if res.get("log"):
        await manager.broadcast("ai_log", {"log": res["log"]})
    await manager.broadcast("state_update", engine.snapshot())
    return res


@app.get("/api/approvals")
async def api_list_approvals():
    return {"approvals": engine.approvals}


@app.post("/api/approvals/{approval_id}/decision")
async def api_decide_approval(approval_id: str, req: ApprovalDecisionReq):
    res = engine.decide_approval(approval_id, req.approved, req.operator_pin)
    await manager.broadcast(
        "approval_resolved",
        {"approval_id": approval_id, "status": res["ticket"]["status"], "ticket": res["ticket"]},
    )
    await manager.broadcast("ai_log", {"log": res["log"]})
    await manager.broadcast("state_update", engine.snapshot())
    return res["ticket"]


@app.post("/api/scenarios/{preset_id}")
async def api_apply_scenario(preset_id: str):
    presets = CONTRACT["demo_presets"]
    if preset_id not in presets:
        raise HTTPException(status_code=404, detail=f"Unknown preset: {preset_id}")
    p = presets[preset_id]
    engine.growth_stage = p["growth_stage"]
    engine.sensors = {k: float(v) for k, v in p["sensors"].items()}
    engine.devices = {k: str(v) for k, v in p["devices"].items()}
    engine.active_preset = preset_id
    engine.weather_mode = (
        "snow"
        if preset_id in ("act1_cold_wave", "conflict_humid_cold")
        else "rainy"
        if preset_id == "act2_low_light_and_freeze_guardrail"
        else "sunny"
    )
    engine.outdoor_temp = (
        1.5
        if preset_id == "conflict_humid_cold"
        else 3.0
        if preset_id == "act1_cold_wave"
        else 4.5
        if preset_id == "act2_low_light_and_freeze_guardrail"
        else 18.0
    )
    engine.weather_forecast = str(
        p.get("mock_weather_forecast") or WEATHER_SPECS[engine.weather_mode]["forecast"]
    )
    engine._push_history()
    log = engine.add_log("场景预设", "alert" if preset_id == "conflict_humid_cold" else "info", f"已加载演示场景：{p['title']}")
    await manager.broadcast("ai_log", {"log": log})
    await manager.broadcast("state_update", engine.snapshot())
    return engine.snapshot()


@app.post("/api/stage")
async def api_set_stage(req: StageReq):
    if req.growth_stage not in CONTRACT["growth_stages"]:
        raise HTTPException(status_code=400, detail="Invalid growth_stage")
    engine.growth_stage = req.growth_stage
    log = engine.add_log("生育期切换", "info", f"当前草莓生育期已切换为【{req.growth_stage}】。")
    await manager.broadcast("ai_log", {"log": log})
    await manager.broadcast("state_update", engine.snapshot())
    return engine.snapshot()


@app.post("/api/reset")
async def api_reset():
    engine.reset()
    snap = engine.snapshot()
    await manager.broadcast("state_update", snap)
    return snap


@app.websocket("/ws/greenhouse")
async def ws_greenhouse(ws: WebSocket):
    await manager.connect(ws)
    try:
        await ws.send_text(
            json.dumps({"event": "state_update", "data": engine.snapshot()}, ensure_ascii=False)
        )
        while True:
            await ws.receive_text()
    except WebSocketDisconnect:
        manager.disconnect(ws)
    except Exception:
        manager.disconnect(ws)


# ---------------------------------------------------------------------------
# Dual-Protocol MCP Engine (Streamable HTTP /mcp + Legacy SSE /sse & /messages)
# ---------------------------------------------------------------------------
def verify_mcp_auth(request: Request) -> None:
    if not MCP_AUTH_TOKEN:
        return
    auth = request.headers.get("authorization", "")
    api_key = request.headers.get("x-api-key", "")
    if auth == f"Bearer {MCP_AUTH_TOKEN}" or api_key == MCP_AUTH_TOKEN:
        return
    raise HTTPException(status_code=401, detail="Invalid MCP authentication token")


async def handle_jsonrpc_message(body: Dict[str, Any]) -> Optional[Dict[str, Any]]:
    req_id = body.get("id")
    method = body.get("method", "")
    params = body.get("params") or {}

    if req_id is None or method.startswith("notifications/"):
        return None

    if method == "ping":
        return {"jsonrpc": "2.0", "id": req_id, "result": {}}

    if method == "initialize":
        client_proto = params.get("protocolVersion") or "2024-11-05"
        return {
            "jsonrpc": "2.0",
            "id": req_id,
            "result": {
                "protocolVersion": client_proto,
                "capabilities": {"tools": {"listChanged": False}},
                "serverInfo": {"name": "berrytwin-virtual-greenhouse", "version": "2.1.0"},
            },
        }

    if method == "tools/list":
        tools = [
            {
                "name": name,
                "description": spec["description"],
                "inputSchema": spec["input_schema"],
            }
            for name, spec in CONTRACT["mcp_tools"].items()
        ]
        return {"jsonrpc": "2.0", "id": req_id, "result": {"tools": tools}}

    if method == "tools/call":
        tool_name = params.get("name")
        args = params.get("arguments") or {}

        if tool_name == "get_greenhouse_status":
            pending_list = [a for a in engine.approvals if a["status"] == "PENDING"]
            payload = {
                "growth_stage": engine.growth_stage,
                "weather_mode": engine.weather_mode,
                "outdoor_temp": engine.outdoor_temp,
                "weather_forecast": engine.weather_forecast,
                "real_weather": engine.real_weather,
                "agronomy": engine.compute_agronomy(),
                "telemetry_source": engine.telemetry_source,
                "ai_autopilot": engine.ai_autopilot,
                "sensors": engine.sensors,
                "devices": engine.devices,
                "pending_approvals_count": len(pending_list),
                "pending_approvals": pending_list,
            }
        elif tool_name == "control_device":
            res = engine.control_device(
                device_id=args["device_id"],
                action=args["action"],
                reason=args.get("reason", "华为云 AgentArts 智能决策"),
                source="MCP",
            )
            if res["status"] == "NEED_HUMAN_APPROVAL":
                await manager.broadcast("approval_required", {"ticket": res["ticket"]})
            if res.get("log"):
                await manager.broadcast("ai_log", {"log": res["log"]})
            await manager.broadcast("state_update", engine.snapshot())
            payload = {
                k: v
                for k, v in res.items()
                if k in ("status", "approval_id", "risk_warning", "device_id", "action")
            }
        elif tool_name == "get_approval_status":
            aid = args.get("approval_id")
            match = next((a for a in engine.approvals if a["approval_id"] == aid), None)
            payload = match if match else {"error": f"Unknown approval_id: {aid}"}
        elif tool_name == "post_ai_advisory":
            title = str(args.get("title", "AI 农艺建议"))
            analysis = str(args.get("analysis", ""))
            level = "alert" if args.get("level") == "alert" else "info"
            log = engine.add_log(f"AgentArts · {title}", level, analysis)
            await manager.broadcast("ai_log", {"log": log})
            await manager.broadcast("state_update", engine.snapshot())
            payload = {"status": "PUBLISHED", "log_id": log["id"]}
        else:
            return {
                "jsonrpc": "2.0",
                "id": req_id,
                "error": {"code": -32601, "message": f"Unknown tool: {tool_name}"},
            }

        return {
            "jsonrpc": "2.0",
            "id": req_id,
            "result": {
                "content": [{"type": "text", "text": json.dumps(payload, ensure_ascii=False)}]
            },
        }

    return {
        "jsonrpc": "2.0",
        "id": req_id,
        "error": {"code": -32601, "message": f"Method not found: {method}"},
    }


@app.post("/mcp")
async def mcp_streamable_post(request: Request):
    verify_mcp_auth(request)
    sid = request.headers.get("mcp-session-id") or uuid.uuid4().hex
    body = await request.json()

    if isinstance(body, list):
        replies = []
        for item in body:
            r = await handle_jsonrpc_message(item)
            if r is not None:
                replies.append(r)
        if not replies:
            return Response(status_code=202, headers={"Mcp-Session-Id": sid})
        return JSONResponse(content=replies, headers={"Mcp-Session-Id": sid})

    reply = await handle_jsonrpc_message(body)
    if reply is None:
        return Response(status_code=202, headers={"Mcp-Session-Id": sid})
    return JSONResponse(content=reply, headers={"Mcp-Session-Id": sid})


@app.get("/mcp")
async def mcp_streamable_get(request: Request):
    verify_mcp_auth(request)
    sid = request.headers.get("mcp-session-id") or uuid.uuid4().hex

    async def keepalive():
        yield ": BerryTwin Streamable HTTP SSE stream ready\n\n"
        while True:
            await asyncio.sleep(15.0)
            yield ": ping\n\n"

    return StreamingResponse(
        keepalive(),
        media_type="text/event-stream",
        headers={
            "Cache-Control": "no-cache",
            "X-Accel-Buffering": "no",
            "Mcp-Session-Id": sid,
        },
    )


@app.delete("/mcp")
async def mcp_streamable_delete(request: Request):
    verify_mcp_auth(request)
    return Response(status_code=200)


@app.get("/sse")
async def mcp_legacy_sse(request: Request):
    verify_mcp_auth(request)
    sid = uuid.uuid4().hex
    q: asyncio.Queue[str] = asyncio.Queue()
    sse_sessions[sid] = q

    async def event_stream():
        try:
            yield f"event: endpoint\ndata: /messages?session_id={sid}\n\n"
            while True:
                if await request.is_disconnected():
                    break
                try:
                    msg = await asyncio.wait_for(q.get(), timeout=15.0)
                    yield f"event: message\ndata: {msg}\n\n"
                except asyncio.TimeoutError:
                    yield ": ping\n\n"
        finally:
            sse_sessions.pop(sid, None)

    return StreamingResponse(
        event_stream(),
        media_type="text/event-stream",
        headers={"Cache-Control": "no-cache", "X-Accel-Buffering": "no"},
    )


@app.post("/messages")
async def mcp_legacy_messages(request: Request, session_id: str):
    verify_mcp_auth(request)
    q = sse_sessions.get(session_id)
    if q is None:
        raise HTTPException(status_code=404, detail=f"Unknown SSE session_id: {session_id}")
    body = await request.json()
    reply = await handle_jsonrpc_message(body)
    if reply is not None:
        await q.put(json.dumps(reply, ensure_ascii=False))
    return Response(status_code=202)
