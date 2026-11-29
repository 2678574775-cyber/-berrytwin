"""
BerryTwin (莓智控) — Single-Port FastAPI State Machine, 1Hz Micro-Climate Sim,
Ticket-Based Physical Safety Guardrail, God-Mode Weather & AI Auto-Pilot,
WebSocket Broadcast & Huawei Cloud AgentArts Dual-Protocol MCP (/mcp + /sse).
"""

import asyncio
from contextlib import asynccontextmanager
from datetime import datetime
import json
import os
from pathlib import Path
import random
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
        self.logs: List[Dict[str, Any]] = [
            {
                "id": f"init-{uuid.uuid4().hex[:6]}",
                "time": now_hms(),
                "tag": "云端中枢",
                "level": "info",
                "message": "FastAPI 跨端同步中枢已就绪（WebSocket + 双协议 MCP + AI 自动托管）。",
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
            "ai_autopilot": self.ai_autopilot,
            "agentarts_connected": bool(self.agentarts_webhook_url),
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
        s = self.sensors
        d = self.devices

        d_temp = (self.outdoor_temp - s["temperature"]) * (
            0.055 if d["roof_vent"] == "OPEN" else 0.010
        )
        if d["heater"] == "ON":
            d_temp += 0.35
        if d["exhaust_fan"] == "ON":
            d_temp -= 0.14
        s["temperature"] = round(clamp(s["temperature"] + d_temp, -10.0, 50.0), 1)

        d_hum = 0.05
        if d["exhaust_fan"] == "ON":
            d_hum -= 0.65
        if d["roof_vent"] == "OPEN":
            d_hum -= 0.35
        if d["drip_pump"] == "ON":
            d_hum += 0.25
        if d["heater"] == "ON":
            d_hum -= 0.20
        s["humidity"] = round(clamp(s["humidity"] + d_hum, 15.0, 98.0), 1)

        target_light = (
            max(s["light_intensity"], 18500.0)
            if d["grow_light"] == "ON"
            else s["light_intensity"]
        )
        d_light = (target_light - s["light_intensity"]) * 0.28 if d["grow_light"] == "ON" else 0.0
        s["light_intensity"] = round(clamp(s["light_intensity"] + d_light, 0.0, 60000.0))

        d_co2 = -1.2
        if d["exhaust_fan"] == "ON" or d["roof_vent"] == "OPEN":
            d_co2 += (620.0 - s["co2"]) * 0.08
        s["co2"] = round(clamp(s["co2"] + d_co2, 250.0, 2400.0))

        d_soil = -0.04
        if d["drip_pump"] == "ON":
            d_soil += 0.60
        s["soil_moisture"] = round(clamp(s["soil_moisture"] + d_soil, 15.0, 96.0), 1)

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

        # Physical-grade Ticket Guardrail: high-risk devices NEVER execute without human decision!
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
                and self.sensors["temperature"] <= 10.0
            )
            risk_warning = (
                f"低温冻害红线告警：当前棚温仅 {self.sensors['temperature']}°C（≤10°C），开启顶窗将造成花期/果期冻害！"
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
        """Evaluate agronomic thresholds and return triggered control results (cooldown-safe)."""
        now = time.monotonic()
        s = self.sensors
        d = self.devices
        stage = self.growth_stage
        ranges = STAGE_RANGES.get(stage, STAGE_RANGES["现蕾开花期"])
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
                        f"光照 {int(s['light_intensity'])} Lux 低于{stage}下限，AI 自动开启补光灯。",
                        source="AUTOPILOT",
                    )
                )
        elif s["light_intensity"] >= 26000 and d["grow_light"] == "ON" and self.weather_mode in ("sunny", "heatwave"):
            if can_fire("grow_light_off"):
                results.append(
                    self.control_device(
                        "grow_light",
                        "OFF",
                        f"自然光照已达 {int(s['light_intensity'])} Lux，AI 自动关闭补光灯节能。",
                        source="AUTOPILOT",
                    )
                )

        # 2. Low-risk: Exhaust Fan (high humidity or high temperature)
        max_hum = ranges["humidity"][1]
        max_temp = ranges["temperature"][1]
        if (s["humidity"] > max_hum + 7.0 or s["temperature"] > max_temp + 4.0) and d["exhaust_fan"] != "ON":
            if can_fire("exhaust_fan_on"):
                results.append(
                    self.control_device(
                        "exhaust_fan",
                        "ON",
                        f"棚内温湿度异常（{s['temperature']}°C / {s['humidity']}%RH），AI 自动开启排风扇通风降湿。",
                        source="AUTOPILOT",
                    )
                )
        elif s["humidity"] <= max_hum - 5.0 and s["temperature"] <= max_temp and d["exhaust_fan"] == "ON":
            if can_fire("exhaust_fan_off"):
                results.append(
                    self.control_device(
                        "exhaust_fan",
                        "OFF",
                        f"温湿度已回归适宜区间（{s['temperature']}°C / {s['humidity']}%RH），AI 关闭排风扇。",
                        source="AUTOPILOT",
                    )
                )

        # 3. High-risk: Cold protection (close roof_vent / open heater via guardrail ticket)
        if s["temperature"] <= 10.0 or self.outdoor_temp <= 5.0:
            if d["roof_vent"] == "OPEN" and not self.has_pending_ticket("roof_vent", "CLOSED"):
                if can_fire("vent_close_cold", 15.0):
                    results.append(
                        self.control_device(
                            "roof_vent",
                            "CLOSED",
                            f"寒潮/低温预警（棚内 {s['temperature']}°C / 棚外 {self.outdoor_temp}°C），申请紧急关闭顶窗防冻。",
                            source="AUTOPILOT",
                        )
                    )
            if s["temperature"] <= 10.0 and d["heater"] == "OFF" and not self.has_pending_ticket("heater", "ON"):
                if can_fire("heater_on_cold", 15.0):
                    results.append(
                        self.control_device(
                            "heater",
                            "ON",
                            f"棚温跌至 {s['temperature']}°C（低于{stage}冻害警戒），申请人工审批开启暖风机补温。",
                            source="AUTOPILOT",
                        )
                    )

        # 4. High-risk: Heatwave roof vent relief
        if s["temperature"] >= 30.0 and d["roof_vent"] == "CLOSED" and not self.has_pending_ticket("roof_vent", "OPEN"):
            if can_fire("vent_open_heat", 15.0):
                results.append(
                    self.control_device(
                        "roof_vent",
                        "OPEN",
                        f"棚内高温达 {s['temperature']}°C（>{max_temp}°C），申请开启屋脊天窗强力散热。",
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
                        f"土壤湿度降至 {s['soil_moisture']}%，申请开启滴灌水泵补充水肥。",
                        source="AUTOPILOT",
                    )
                )

        return results


engine = GreenhouseEngine()


async def dispatch_autopilot(force: bool = False) -> None:
    """Invoke external Huawei Cloud AgentArts webhook if configured, or run built-in AI policy."""
    if not engine.ai_autopilot and not force:
        return

    if engine.agentarts_webhook_url:
        now = time.monotonic()
        if force or (now - engine.last_webhook_ts >= 10.0):
            engine.last_webhook_ts = now
            headers = {"Content-Type": "application/json"}
            if engine.agentarts_api_token:
                headers["Authorization"] = f"Bearer {engine.agentarts_api_token}"
            payload = {
                "query": "上帝视角环境状态已发生变化，请立即调用 get_greenhouse_status 工具查看当前温室传感器与天气预报，按草莓生育期规范自主决策并通过 control_device 执行动作。",
                "context": engine.snapshot(),
            }
            try:
                async with httpx.AsyncClient(timeout=8.0) as client:
                    await client.post(engine.agentarts_webhook_url, json=payload, headers=headers)
                return
            except Exception as exc:
                err_log = engine.add_log(
                    "AgentArts 回调",
                    "alert",
                    f"外部 AgentArts Webhook 调用异常（{exc}），已降级为本地托管策略。",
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
            await dispatch_autopilot(force=False)
        if manager.active:
            await manager.broadcast("state_update", engine.snapshot())


@asynccontextmanager
async def lifespan(_app: FastAPI):
    task = asyncio.create_task(physics_background_loop())
    try:
        yield
    finally:
        task.cancel()


app = FastAPI(title="BerryTwin Greenhouse Sync & Dual-Protocol MCP Backend", version="2.0.0", lifespan=lifespan)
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


class AutopilotReq(BaseModel):
    enabled: bool


class AgentArtsConfigReq(BaseModel):
    webhook_url: str = ""
    api_token: str = ""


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


@app.post("/api/weather")
async def api_set_weather(req: WeatherReq):
    log = engine.apply_weather(req.weather_mode, apply_shock=req.apply_shock)
    await manager.broadcast("ai_log", {"log": log})
    await manager.broadcast("state_update", engine.snapshot())
    if engine.ai_autopilot:
        await dispatch_autopilot(force=False)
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
    await dispatch_autopilot(force=True)
    if not engine.logs or engine.logs[0]["tag"] not in ("AI 托管", "护栏拦截", "MCP 自动"):
        log = engine.add_log(
            "AI 巡检",
            "info",
            f"已检索【{engine.growth_stage}】规范，当前传感器与天气（{engine.weather_mode}）处于稳态或已处于调控中。",
        )
        await manager.broadcast("ai_log", {"log": log})
    await manager.broadcast("state_update", engine.snapshot())
    return engine.snapshot()


@app.post("/api/agentarts/config")
async def api_config_agentarts(req: AgentArtsConfigReq):
    engine.agentarts_webhook_url = req.webhook_url.strip()
    engine.agentarts_api_token = req.api_token.strip()
    log = engine.add_log(
        "AgentArts 桥接",
        "info",
        f"{'已绑定华为云 AgentArts Webhook 触发器' if engine.agentarts_webhook_url else '已清空外部 Webhook，使用内置策略'}。",
    )
    await manager.broadcast("ai_log", {"log": log})
    await manager.broadcast("state_update", engine.snapshot())
    return {"connected": bool(engine.agentarts_webhook_url)}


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
        if preset_id == "act1_cold_wave"
        else "rainy"
        if preset_id == "act2_low_light_and_freeze_guardrail"
        else "sunny"
    )
    engine.outdoor_temp = (
        3.0
        if preset_id == "act1_cold_wave"
        else 4.5
        if preset_id == "act2_low_light_and_freeze_guardrail"
        else 18.0
    )
    engine.weather_forecast = str(
        p.get("mock_weather_forecast") or WEATHER_SPECS[engine.weather_mode]["forecast"]
    )
    engine._push_history()
    log = engine.add_log("场景预设", "info", f"已加载演示场景：{p['title']}")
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

    # JSON-RPC notifications (no id, or notifications/*) do not expect a JSON-RPC result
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
                "serverInfo": {"name": "berrytwin-virtual-greenhouse", "version": "2.0.0"},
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
