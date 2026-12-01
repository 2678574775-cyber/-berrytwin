import {
  AgronomyMetrics,
  ApprovalTicket,
  ChatActionBadge,
  CONTRACT,
  DeviceId,
  DeviceStates,
  DiagnosisAnalyzeResult,
  DiagnosisConfirmResult,
  GreenhouseSnapshot,
  GrowthStage,
  LogEntry,
  LogLevel,
  MarketingPost,
  PesticideLock,
  PresetId,
  RealRegionKey,
  SensorData,
  SensorHistory,
  SensorKey,
  STAGE_OPTIMAL_RANGES,
  TracePassport,
  VisualMetrics,
  WeatherMode,
} from "../types";

const STORAGE_KEY = "berrytwin_state_v2";
const BACKEND_URL_KEY = "berrytwin_backend_url";
const CHANNEL_NAME = "berrytwin_sync";
const DEMO_OPERATOR_PIN = "1234";
const HISTORY_LEN = 45;

function nowStr(): string {
  return new Date().toLocaleTimeString("zh-CN", { hour12: false });
}

function clamp(val: number, min: number, max: number): number {
  return Math.max(min, Math.min(max, val));
}

function defaultSensors(): SensorData {
  return {
    temperature: CONTRACT.sensors.temperature.default,
    humidity: CONTRACT.sensors.humidity.default,
    light_intensity: CONTRACT.sensors.light_intensity.default,
    co2: CONTRACT.sensors.co2.default,
    soil_moisture: CONTRACT.sensors.soil_moisture.default,
  };
}

function createInitialHistory(sensors: SensorData): SensorHistory {
  return {
    temperature: Array(HISTORY_LEN).fill(sensors.temperature),
    humidity: Array(HISTORY_LEN).fill(sensors.humidity),
    light_intensity: Array(HISTORY_LEN).fill(sensors.light_intensity),
    co2: Array(HISTORY_LEN).fill(sensors.co2),
    soil_moisture: Array(HISTORY_LEN).fill(sensors.soil_moisture),
  };
}

function pushHistory(prev: SensorHistory, s: SensorData): SensorHistory {
  const push = (arr: number[], v: number) => [...arr.slice(-(HISTORY_LEN - 1)), v];
  return {
    temperature: push(prev.temperature, s.temperature),
    humidity: push(prev.humidity, s.humidity),
    light_intensity: push(prev.light_intensity, s.light_intensity),
    co2: push(prev.co2, s.co2),
    soil_moisture: push(prev.soil_moisture, s.soil_moisture),
  };
}

function defaultDevices(): DeviceStates {
  return {
    grow_light: CONTRACT.devices.grow_light.default_state,
    exhaust_fan: CONTRACT.devices.exhaust_fan.default_state,
    roof_vent: CONTRACT.devices.roof_vent.default_state,
    drip_pump: CONTRACT.devices.drip_pump.default_state,
    heater: CONTRACT.devices.heater.default_state,
  };
}

function loadSavedBackendUrl(): string {
  try {
    return localStorage.getItem(BACKEND_URL_KEY) || "";
  } catch {
    return "";
  }
}

function computeLocalAgronomy(sensors: SensorData, devices: DeviceStates): AgronomyMetrics {
  const t = sensors.temperature;
  const rh = clamp(sensors.humidity, 5, 100);
  const es = 0.61078 * Math.exp((17.27 * t) / (t + 237.3));
  const vpd = Number(Math.max(0, es * (1 - rh / 100)).toFixed(2));
  const gamma = Math.log(rh / 100) + (17.27 * t) / (237.3 + t);
  const dew = Number(((237.3 * gamma) / (17.27 - gamma)).toFixed(1));
  const margin = Number((t - dew).toFixed(1));
  const power = Number(
    (
      0.05 +
      (devices.grow_light === "ON" ? 1.6 : 0) +
      (devices.exhaust_fan === "ON" ? 1.1 : 0) +
      (devices.drip_pump === "ON" ? 0.75 : 0) +
      (devices.heater === "ON" ? 4.5 : 0) +
      (devices.roof_vent === "OPEN" ? 0.02 : 0)
    ).toFixed(2)
  );
  return {
    vpd_kpa: vpd,
    vpd_status: vpd < 0.45 ? "结露高危" : vpd <= 1.25 ? "理想区间" : "蒸腾偏干",
    dew_point_c: dew,
    dew_margin_c: margin,
    condensation_risk: margin <= 1.8 ? "高危" : margin <= 3.5 ? "注意" : "安全",
    dli_mol: 8.2,
    dli_target_mol: 14.0,
    dli_progress_pct: 58.6,
    ec_ms: 1.48,
    ph: 6.02,
    power_kw: power,
    daily_kwh: 2.4,
    daily_cost_cny: 1.32,
  };
}

function createInitialSnapshot(): GreenhouseSnapshot {
  const sensors = defaultSensors();
  const devices = defaultDevices();
  return {
    growth_stage: CONTRACT.default_growth_stage as GrowthStage,
    sensors,
    history: createInitialHistory(sensors),
    devices,
    approvals: [],
    logs: [
      {
        id: "init-1",
        time: nowStr(),
        tag: "系统就绪",
        level: "info",
        message: "莓智控数字孪生引擎已初始化（1Hz 微气候仿真 + 物理级安全护栏激活）。",
      },
    ],
    mode: "mock",
    backend_url: loadSavedBackendUrl(),
    weather_mode: "sunny",
    weather_forecast: "天气晴朗光照充足，日间室外温度约 19.5°C。",
    real_weather: null,
    agronomy: computeLocalAgronomy(sensors, devices),
    telemetry_source: "simulation",
    hardware_source_id: null,
    ai_autopilot: true,
    outdoor_temp: 19.5,
    active_preset: null,
  };
}

export type Listener = (snapshot: GreenhouseSnapshot) => void;

class GreenhouseClient {
  private state: GreenhouseSnapshot;
  private listeners = new Set<Listener>();
  private channel: BroadcastChannel | null = null;
  private ws: WebSocket | null = null;
  private physicsTimer: number | null = null;
  private reconnectTimer: number | null = null;
  private manualMockOverride = false;
  private tabId = Math.random().toString(36).slice(2, 9);

  constructor() {
    this.state = this.loadPersisted() ?? createInitialSnapshot();
    this.setupBroadcast();
    this.startPhysicsLoop();
    this.setupVisibilityResync();
    void this.probeLiveBackend(this.state.backend_url, true);
  }

  private setupVisibilityResync(): void {
    if (typeof document === "undefined") return;
    document.addEventListener("visibilitychange", () => {
      if (document.visibilityState !== "visible" || this.manualMockOverride) return;
      if (this.state.mode === "live") {
        void this.probeLiveBackend(this.state.backend_url, true);
      }
    });
  }

  private apiBase(customUrl?: string): string {
    const raw = (customUrl ?? this.state.backend_url).trim().replace(/\/+$/, "");
    return raw;
  }

  private loadPersisted(): GreenhouseSnapshot | null {
    try {
      const raw = localStorage.getItem(STORAGE_KEY);
      if (!raw) return null;
      const parsed = JSON.parse(raw) as GreenhouseSnapshot;
      if (parsed && parsed.sensors && parsed.devices) {
        return {
          ...parsed,
          history: parsed.history || createInitialHistory(parsed.sensors),
          weather_mode: parsed.weather_mode || "sunny",
          agronomy: parsed.agronomy || computeLocalAgronomy(parsed.sensors, parsed.devices),
          telemetry_source: parsed.telemetry_source || "simulation",
          ai_autopilot: parsed.ai_autopilot ?? true,
          backend_url: loadSavedBackendUrl(),
          mode: "mock",
        };
      }
    } catch {
      // ignore corrupted local storage
    }
    return null;
  }

  private persistAndBroadcast(emitCrossTab = true): void {
    try {
      localStorage.setItem(STORAGE_KEY, JSON.stringify(this.state));
    } catch {
      // ignore quota issues
    }
    if (emitCrossTab && this.channel) {
      this.channel.postMessage({ sender: this.tabId, snapshot: this.state });
    }
    this.notify();
  }

  private setupBroadcast(): void {
    if (typeof BroadcastChannel === "undefined") return;
    this.channel = new BroadcastChannel(CHANNEL_NAME);
    this.channel.onmessage = (
      ev: MessageEvent<{ sender?: string; snapshot?: GreenhouseSnapshot }>
    ) => {
      if (!ev.data || ev.data.sender === this.tabId || !ev.data.snapshot) return;
      if (this.state.mode === "live") return;
      this.state = ev.data.snapshot;
      this.notify();
    };
  }

  private async probeLiveBackend(customUrl = "", silent = false): Promise<boolean> {
    const base = this.apiBase(customUrl);
    try {
      const res = await fetch(`${base}/api/health`, { signal: AbortSignal.timeout(1500) });
      if (!res.ok) return false;
      const stateRes = await fetch(`${base}/api/state`, { signal: AbortSignal.timeout(2000) });
      if (!stateRes.ok) return false;
      const remote = (await stateRes.json()) as Partial<GreenhouseSnapshot>;
      const nextSensors = remote.sensors ?? this.state.sensors;
      this.state = {
        ...this.state,
        ...remote,
        sensors: nextSensors,
        history: pushHistory(this.state.history, nextSensors),
        backend_url: base,
        mode: "live",
      };
      this.appendLog(
        "云端联机",
        "info",
        `已成功连接 FastAPI 实时后端（${base || "本地代理 :8000"}）与 WebSocket。`
      );
      this.connectWebSocket(base);
      return true;
    } catch {
      if (!silent) {
        this.appendLog(
          "联机失败",
          "alert",
          `无法连接后端 ${base || "http://localhost:8000"}，当前保持本地仿真模式。`
        );
      }
      return false;
    }
  }

  public async connectLiveBackend(
    customUrl: string
  ): Promise<{ ok: boolean; message: string }> {
    this.manualMockOverride = false;
    const cleaned = customUrl.trim().replace(/\/+$/, "");
    try {
      localStorage.setItem(BACKEND_URL_KEY, cleaned);
    } catch {
      // ignore
    }
    if (this.reconnectTimer !== null) {
      window.clearTimeout(this.reconnectTimer);
      this.reconnectTimer = null;
    }
    if (this.ws) {
      this.ws.close();
      this.ws = null;
    }
    const ok = await this.probeLiveBackend(cleaned, false);
    if (ok) {
      return {
        ok: true,
        message: `已连接实时后端：${cleaned || "同源代理 (:8000)"}`,
      };
    }
    return {
      ok: false,
      message: `连接失败：请确认队友后端已启动且开启 CORS（测试地址：${
        cleaned || "http://localhost:8000"
      }/api/health）`,
    };
  }

  public disconnectToMock(): void {
    this.manualMockOverride = true;
    if (this.reconnectTimer !== null) {
      window.clearTimeout(this.reconnectTimer);
      this.reconnectTimer = null;
    }
    if (this.ws) {
      this.ws.close();
      this.ws = null;
    }
    this.state = { ...this.state, mode: "mock" };
    this.appendLog("模式切换", "info", "已手动切换回本地 1Hz 独立仿真演示模式。");
  }

  private connectWebSocket(base: string): void {
    if (this.ws && (this.ws.readyState === WebSocket.OPEN || this.ws.readyState === WebSocket.CONNECTING)) {
      return;
    }
    let wsUrl: string;
    if (base) {
      const parsed = new URL(base);
      const proto = parsed.protocol === "https:" ? "wss:" : "ws:";
      wsUrl = `${proto}//${parsed.host}/ws/greenhouse`;
    } else {
      const proto = window.location.protocol === "https:" ? "wss:" : "ws:";
      wsUrl = `${proto}//${window.location.host}/ws/greenhouse`;
    }
    try {
      this.ws = new WebSocket(wsUrl);
      this.ws.onmessage = (msg) => {
        try {
          const payload = JSON.parse(msg.data) as {
            event?: string;
            data?: Partial<GreenhouseSnapshot> & {
              ticket?: ApprovalTicket;
              log?: LogEntry;
              approval_id?: string;
              status?: ApprovalTicket["status"];
            };
          };
          if (!payload.data) return;
          if (payload.event === "state_update") {
            const nextSensors = payload.data.sensors ?? this.state.sensors;
            this.state = {
              ...this.state,
              ...payload.data,
              sensors: nextSensors,
              history: pushHistory(this.state.history, nextSensors),
              mode: "live",
            };
            this.notify();
          } else if (payload.event === "approval_required" && payload.data.ticket) {
            const exists = this.state.approvals.some(
              (a) => a.approval_id === payload.data?.ticket?.approval_id
            );
            if (!exists) {
              this.state = {
                ...this.state,
                approvals: [payload.data.ticket, ...this.state.approvals],
              };
            }
            this.notify();
          } else if (payload.event === "approval_resolved" && payload.data.approval_id) {
            this.state = {
              ...this.state,
              approvals: this.state.approvals.map((t) =>
                t.approval_id === payload.data?.approval_id
                  ? { ...t, status: payload.data.status || "RESOLVED" as ApprovalTicket["status"] }
                  : t
              ),
            };
            this.notify();
          } else if (payload.event === "ai_log" && payload.data.log) {
            this.state = {
              ...this.state,
              logs: [payload.data.log, ...this.state.logs].slice(0, 60),
            };
            this.notify();
          }
        } catch {
          // ignore malformed ws frame
        }
      };
      this.ws.onclose = () => {
        this.ws = null;
        if (!this.manualMockOverride && this.state.mode === "live") {
          if (this.reconnectTimer !== null) window.clearTimeout(this.reconnectTimer);
          this.reconnectTimer = window.setTimeout(() => {
            this.reconnectTimer = null;
            if (!this.manualMockOverride) {
              void this.probeLiveBackend(this.state.backend_url, true);
            }
          }, 2500);
        }
      };
    } catch {
      // ignore ws errors
    }
  }

  private startPhysicsLoop(): void {
    if (this.physicsTimer !== null) window.clearInterval(this.physicsTimer);
    this.physicsTimer = window.setInterval(() => {
      if (this.state.mode === "live") return;
      const s = { ...this.state.sensors };
      const d = this.state.devices;
      const outT = this.state.outdoor_temp;

      let dTemp = (outT - s.temperature) * (d.roof_vent === "OPEN" ? 0.055 : 0.008);
      if (d.heater === "ON") dTemp += 0.35;
      if (d.exhaust_fan === "ON") dTemp -= 0.14;
      s.temperature = Number(clamp(s.temperature + dTemp, -10, 50).toFixed(1));

      let dHum = 0.05;
      if (d.exhaust_fan === "ON") dHum -= 0.65;
      if (d.roof_vent === "OPEN") dHum -= 0.35;
      if (d.drip_pump === "ON") dHum += 0.25;
      if (d.heater === "ON") dHum -= 0.20;
      s.humidity = Number(clamp(s.humidity + dHum, 15, 98).toFixed(1));

      const targetLight =
        d.grow_light === "ON" ? Math.max(s.light_intensity, 18500) : s.light_intensity;
      const dLight = d.grow_light === "ON" ? (targetLight - s.light_intensity) * 0.28 : 0;
      s.light_intensity = Math.round(clamp(s.light_intensity + dLight, 0, 60000));

      let dCo2 = -1.2;
      if (d.exhaust_fan === "ON" || d.roof_vent === "OPEN") {
        dCo2 += (620 - s.co2) * 0.08;
      }
      s.co2 = Math.round(clamp(s.co2 + dCo2, 250, 2400));

      let dSoil = -0.04;
      if (d.drip_pump === "ON") dSoil += 0.60;
      s.soil_moisture = Number(clamp(s.soil_moisture + dSoil, 15, 96).toFixed(1));

      this.state = {
        ...this.state,
        sensors: s,
        history: pushHistory(this.state.history, s),
        agronomy: computeLocalAgronomy(s, d),
      };
      this.persistAndBroadcast(false);
    }, 1000);
  }

  public getSnapshot(): GreenhouseSnapshot {
    return this.state;
  }

  public subscribe(fn: Listener): () => void {
    this.listeners.add(fn);
    fn(this.state);
    return () => this.listeners.delete(fn);
  }

  private notify(): void {
    for (const fn of this.listeners) {
      fn(this.state);
    }
  }

  private appendLog(tag: string, level: LogLevel, message: string): void {
    const entry: LogEntry = {
      id: `${Date.now()}-${Math.random().toString(36).slice(2, 6)}`,
      time: nowStr(),
      tag,
      level,
      message,
    };
    this.state = {
      ...this.state,
      logs: [entry, ...this.state.logs].slice(0, 60),
    };
    this.persistAndBroadcast(true);
  }

  public async setWeatherMode(weather: WeatherMode): Promise<void> {
    if (this.state.mode === "live") {
      try {
        await fetch(`${this.apiBase()}/api/weather`, {
          method: "POST",
          headers: { "Content-Type": "application/json" },
          body: JSON.stringify({ weather_mode: weather, apply_shock: true }),
        });
        return;
      } catch {
        // fallback locally
      }
    }
    const outTempMap: Record<WeatherMode, number> = {
      sunny: 19.5,
      rainy: 12.0,
      snow: 1.5,
      heatwave: 37.5,
      night: 9.0,
    };
    const shockMap: Record<WeatherMode, Partial<SensorData>> = {
      sunny: { light_intensity: 21500, humidity: 61.0 },
      rainy: { light_intensity: 2600, humidity: 84.5, temperature: 17.5 },
      snow: { temperature: 7.5, light_intensity: 5200, humidity: 72.0 },
      heatwave: { temperature: 33.5, light_intensity: 42000, humidity: 46.0 },
      night: { light_intensity: 120, temperature: 14.5 },
    };
    const nextSensors = { ...this.state.sensors, ...shockMap[weather] };
    this.state = {
      ...this.state,
      weather_mode: weather,
      outdoor_temp: outTempMap[weather],
      sensors: nextSensors,
      history: pushHistory(this.state.history, nextSensors),
    };
    const names: Record<WeatherMode, string> = {
      sunny: "晴朗微风",
      rainy: "阴雨寡照",
      snow: "寒潮降雪",
      heatwave: "突发高温",
      night: "夜间巡检",
    };
    this.appendLog("上帝视角 · 天气", "info", `外部环境切换为【${names[weather]}】（棚外 ${outTempMap[weather]}°C）。`);
  }

  public async syncRealWeather(region: RealRegionKey): Promise<{ ok: boolean; message?: string }> {
    if (this.state.mode === "live") {
      try {
        const res = await fetch(`${this.apiBase()}/api/weather/real`, {
          method: "POST",
          headers: { "Content-Type": "application/json" },
          body: JSON.stringify({ region, sync_mode: true }),
        });
        if (res.ok) return { ok: true };
        const err = await res.json().catch(() => ({}));
        return { ok: false, message: err.detail || "气象同步失败" };
      } catch {
        return { ok: false, message: "后端通信失败" };
      }
    }
    this.appendLog("提示", "info", "当前为离线仿真模式；连接后端 (:8000) 后可拉取 Open-Meteo 实时气象。");
    return { ok: false, message: "请先连接实时后端" };
  }

  public async setAutopilot(enabled: boolean): Promise<void> {
    if (this.state.mode === "live") {
      try {
        await fetch(`${this.apiBase()}/api/autopilot`, {
          method: "POST",
          headers: { "Content-Type": "application/json" },
          body: JSON.stringify({ enabled }),
        });
        return;
      } catch {
        // fallback locally
      }
    }
    this.state = { ...this.state, ai_autopilot: enabled };
    this.appendLog("托管策略", "info", `AI 自动托管已${enabled ? "开启" : "暂停"}。`);
  }

  public async setGrowthStage(stage: GrowthStage): Promise<void> {
    if (this.state.mode === "live") {
      try {
        await fetch(`${this.apiBase()}/api/stage`, {
          method: "POST",
          headers: { "Content-Type": "application/json" },
          body: JSON.stringify({ growth_stage: stage }),
        });
      } catch {
        // fallback locally
      }
    }
    this.state = { ...this.state, growth_stage: stage };
    this.appendLog("生育期切换", "info", `当前草莓生育期已切换为【${stage}】。`);
  }

  public async overrideSensors(partial: Partial<SensorData>): Promise<void> {
    if (this.state.mode === "live") {
      try {
        await fetch(`${this.apiBase()}/api/sensors/override`, {
          method: "POST",
          headers: { "Content-Type": "application/json" },
          body: JSON.stringify(partial),
        });
        return;
      } catch {
        // fallback below
      }
    }
    const nextSensors = { ...this.state.sensors, ...partial };
    this.state = {
      ...this.state,
      sensors: nextSensors,
      history: pushHistory(this.state.history, nextSensors),
      agronomy: computeLocalAgronomy(nextSensors, this.state.devices),
    };
    this.persistAndBroadcast(true);
  }

  public async requestDeviceControl(
    deviceId: DeviceId,
    action: string,
    reason: string,
    source: "ai" | "manual" = "manual"
  ): Promise<{ executed: boolean; ticket?: ApprovalTicket }> {
    if (this.state.mode === "live") {
      try {
        const res = await fetch(`${this.apiBase()}/api/devices/control`, {
          method: "POST",
          headers: { "Content-Type": "application/json" },
          body: JSON.stringify({ device_id: deviceId, action, reason }),
        });
        if (res.ok) {
          const data = (await res.json()) as { status?: string; ticket?: ApprovalTicket };
          return {
            executed: data.status !== "NEED_HUMAN_APPROVAL",
            ticket: data.ticket,
          };
        }
      } catch {
        // fallback below
      }
    }

    const spec = CONTRACT.devices[deviceId];
    const sourceLabel = source === "ai" ? "MCP 自动" : "大屏触发";

    if (spec.requires_human_approval) {
      const isColdVent =
        deviceId === "roof_vent" && action === "OPEN" && this.state.sensors.temperature <= 10.0;
      const riskWarning = isColdVent
        ? `低温冻害红线告警：当前棚温仅 ${this.state.sensors.temperature}°C（≤10°C），开启顶窗将造成花期/果期冻害！`
        : `高风险设备操作拦截：【${spec.label}】设为 ${action} 属于高风险动作，须由管理员在手机 H5 二次审批。`;

      const ticket: ApprovalTicket = {
        approval_id: `APR-${Math.floor(1000 + Math.random() * 9000)}`,
        device_id: deviceId,
        device_label: spec.label,
        action,
        reason,
        risk_warning: riskWarning,
        status: "PENDING",
        created_at: nowStr(),
        sensors_snapshot: { ...this.state.sensors },
      };

      this.state = {
        ...this.state,
        approvals: [ticket, ...this.state.approvals].slice(0, 20),
      };
      this.appendLog(
        "护栏拦截",
        "guardrail",
        `已拦截 ${spec.label}(${deviceId} → ${action})，生成工单 ${ticket.approval_id} 并推送手机 H5 审批。`
      );
      return { executed: false, ticket };
    }

    this.state = {
      ...this.state,
      devices: { ...this.state.devices, [deviceId]: action },
    };
    this.appendLog(
      sourceLabel,
      "auto",
      `${spec.label}(${deviceId}) 已执行 → ${action}。依据：${reason}`
    );
    return { executed: true };
  }

  public async decideApproval(
    approvalId: string,
    approved: boolean,
    pin: string
  ): Promise<{ ok: boolean; error?: string }> {
    if (this.state.mode === "live") {
      try {
        const res = await fetch(`${this.apiBase()}/api/approvals/${approvalId}/decision`, {
          method: "POST",
          headers: { "Content-Type": "application/json" },
          body: JSON.stringify({ approved, operator_pin: pin }),
        });
        if (!res.ok) {
          const err = await res.json().catch(() => ({}));
          return { ok: false, error: err.detail || "审批提交失败" };
        }
        return { ok: true };
      } catch {
        return { ok: false, error: "后端通信失败" };
      }
    }

    if (pin.trim() !== DEMO_OPERATOR_PIN) {
      return { ok: false, error: "操作员 PIN 错误（演示默认 PIN：1234）" };
    }

    const idx = this.state.approvals.findIndex((t) => t.approval_id === approvalId);
    if (idx === -1) return { ok: false, error: "未找到对应工单" };
    const target = this.state.approvals[idx];
    if (target.status !== "PENDING") return { ok: false, error: "该工单已处理" };

    const updated: ApprovalTicket = {
      ...target,
      status: approved ? "APPROVED" : "REJECTED",
      resolved_at: nowStr(),
      resolved_by: "手机端管理员",
    };

    const nextApprovals = [...this.state.approvals];
    nextApprovals[idx] = updated;

    const nextDevices = { ...this.state.devices };
    if (approved) {
      nextDevices[target.device_id] = target.action;
    }

    this.state = {
      ...this.state,
      approvals: nextApprovals,
      devices: nextDevices,
    };
    this.appendLog(
      "人工审批",
      "human",
      `工单 ${approvalId}（${target.device_label} → ${target.action}）已由管理员【${
        approved ? "批准执行" : "拒绝驳回"
      }】。`
    );
    return { ok: true };
  }

  public async runAiInspection(): Promise<void> {
    if (this.state.mode === "live") {
      try {
        await fetch(`${this.apiBase()}/api/ai/trigger`, { method: "POST" });
        return;
      } catch {
        // fallback below
      }
    }
    const s = this.state.sensors;
    const d = this.state.devices;
    const stage = this.state.growth_stage;
    const ranges = STAGE_OPTIMAL_RANGES[stage] ?? STAGE_OPTIMAL_RANGES["现蕾开花期"];

    let acted = false;
    if (s.light_intensity < ranges.light_intensity[0] * 0.6 && d.grow_light !== "ON") {
      await this.requestDeviceControl(
        "grow_light",
        "ON",
        `当前光照 ${s.light_intensity} Lux 低于${stage}下限，低风险自动补光。`,
        "ai"
      );
      acted = true;
    }
    if (s.humidity > ranges.humidity[1] + 8 && d.exhaust_fan !== "ON") {
      await this.requestDeviceControl(
        "exhaust_fan",
        "ON",
        `当前湿度 ${s.humidity}%RH 偏高存在灰霉/白粉病风险，低风险开启排风扇。`,
        "ai"
      );
      acted = true;
    }
    if (s.temperature < 10.0 && d.heater !== "ON") {
      await this.requestDeviceControl(
        "heater",
        "ON",
        `当前棚温 ${s.temperature}°C 触发低温警戒，申请开启暖风机补温。`,
        "ai"
      );
      acted = true;
    }
    if (!acted) {
      this.appendLog(
        "AI 巡检",
        "info",
        `已检索【${stage}】标准，当前各项环境参数处于安全区间或已处于调控状态。`
      );
    }
  }

  public async applyPreset(presetId: PresetId): Promise<void> {
    const weatherMap: Record<PresetId, WeatherMode> = {
      act1_cold_wave: "snow",
      act2_low_light_and_freeze_guardrail: "rainy",
      act3_powdery_mildew: "sunny",
      conflict_humid_cold: "snow",
    };

    if (this.state.mode === "live") {
      try {
        await fetch(`${this.apiBase()}/api/scenarios/${presetId}`, { method: "POST" });
        this.state = { ...this.state, weather_mode: weatherMap[presetId] };
        this.notify();
        return;
      } catch {
        // fallback below
      }
    }
    const preset = CONTRACT.demo_presets[presetId];
    const nextSensors = { ...preset.sensors } as SensorData;
    this.state = {
      ...this.state,
      growth_stage: preset.growth_stage as GrowthStage,
      sensors: nextSensors,
      history: pushHistory(this.state.history, nextSensors),
      devices: { ...preset.devices } as DeviceStates,
      weather_mode: weatherMap[presetId],
      outdoor_temp:
        presetId === "act1_cold_wave"
          ? 3.0
          : presetId === "act2_low_light_and_freeze_guardrail"
          ? 4.5
          : 18.0,
      active_preset: presetId,
      mock_weather_forecast:
        "mock_weather_forecast" in preset ? preset.mock_weather_forecast : undefined,
    };

    if (presetId === "act1_cold_wave") {
      const forecast =
        "mock_weather_forecast" in preset ? preset.mock_weather_forecast : "寒潮预警";
      this.appendLog(
        "第一幕 · 预警",
        "alert",
        `${forecast} AI 建议提前关闭顶窗(roof_vent)并准备暖风机待命。`
      );
    } else if (presetId === "act2_low_light_and_freeze_guardrail") {
      this.appendLog(
        "第二幕 · 预设",
        "info",
        "已模拟阴雨寡照（2800 Lux）与寒潮低温（6.0°C），可触发 AI 自动补光及低温开窗护栏拦截。"
      );
    } else if (presetId === "act3_powdery_mildew") {
      this.appendLog(
        "第三幕 · 预设",
        "alert",
        "已进入果实膨大期高湿场景（86% RH），请在手机端 H5 上传白粉病叶图体验反问诊病闭环。"
      );
    } else if (presetId === "conflict_humid_cold") {
      this.appendLog(
        "复杂冲突 · 预设",
        "alert",
        "高湿 89% + 棚外 1.5°C 寒潮并发：严禁开顶窗排湿，考验智能体开启排风与暖风协同权衡！"
      );
    }
  }

  public async resetState(): Promise<void> {
    if (this.state.mode === "live") {
      try {
        await fetch(`${this.apiBase()}/api/reset`, { method: "POST" });
        return;
      } catch {
        // fallback locally
      }
    }
    const fresh = createInitialSnapshot();
    this.state = {
      ...fresh,
      mode: this.state.mode,
      backend_url: this.state.backend_url,
    };
    this.appendLog("系统复位", "info", "大棚传感器与 5 大设备已复位至标准稳态。");
  }

  public async getAgentArtsConfig(): Promise<{
    connected: boolean;
    webhook_url: string;
    has_token: boolean;
    publish_webhook_url?: string;
    publish_webhook_connected?: boolean;
  } | null> {
    if (this.state.mode !== "live") return null;
    try {
      const res = await fetch(`${this.apiBase()}/api/agentarts/config`);
      if (!res.ok) return null;
      return (await res.json()) as {
        connected: boolean;
        webhook_url: string;
        has_token: boolean;
        publish_webhook_url?: string;
        publish_webhook_connected?: boolean;
      };
    } catch {
      return null;
    }
  }

  public async saveAgentArtsConfig(
    webhookUrl: string,
    apiToken: string,
    publishWebhookUrl?: string
  ): Promise<{ ok: boolean; connected: boolean; message: string }> {
    if (this.state.mode !== "live") {
      return { ok: false, connected: false, message: "请先连接后端服务再配置华为云 AgentArts。" };
    }
    try {
      const payload: Record<string, string> = {
        webhook_url: webhookUrl,
        api_token: apiToken,
      };
      if (publishWebhookUrl !== undefined) {
        payload.publish_webhook_url = publishWebhookUrl;
      }
      const res = await fetch(`${this.apiBase()}/api/agentarts/config`, {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify(payload),
      });
      if (!res.ok) {
        return { ok: false, connected: false, message: "保存 AgentArts 配置失败。" };
      }
      const data = (await res.json()) as { connected: boolean; publish_webhook_connected?: boolean };
      this.state = {
        ...this.state,
        agentarts_connected: data.connected,
        publish_webhook_connected: data.publish_webhook_connected,
      };
      this.notify();
      return {
        ok: true,
        connected: data.connected,
        message: data.connected
          ? "已绑定华为云 AgentArts 对话/托管入口！"
          : "已更新配置（当前使用本地智能引擎）。",
      };
    } catch {
      return { ok: false, connected: false, message: "网络异常，保存失败。" };
    }
  }

  public async sendChatMessage(
    message: string,
    sessionId = "mobile-h5"
  ): Promise<{
    reply: string;
    provider: string;
    provider_label: string;
    actions: ChatActionBadge[];
    time: string;
  }> {
    if (this.state.mode === "live") {
      try {
        const res = await fetch(`${this.apiBase()}/api/chat`, {
          method: "POST",
          headers: { "Content-Type": "application/json" },
          body: JSON.stringify({ message, session_id: sessionId }),
        });
        if (res.ok) {
          const data = (await res.json()) as {
            reply: string;
            provider: string;
            provider_label: string;
            actions?: ChatActionBadge[];
            time?: string;
            snapshot?: Partial<GreenhouseSnapshot>;
          };
          if (data.snapshot) {
            const nextSensors = data.snapshot.sensors ?? this.state.sensors;
            this.state = {
              ...this.state,
              ...data.snapshot,
              sensors: nextSensors,
              history: pushHistory(this.state.history, nextSensors),
              mode: "live",
            };
            this.notify();
          }
          return {
            reply: data.reply,
            provider: data.provider || "local-copilot",
            provider_label: data.provider_label || "本地农艺引擎",
            actions: data.actions || [],
            time: data.time || nowStr(),
          };
        }
      } catch {
        // fallback locally
      }
    }

    // Offline / mock intelligent fallback
    const text = message.trim();
    const s = this.state.sensors;
    const ag = this.state.agronomy;
    const isOff = /关|停/.test(text);
    const rules: Array<[DeviceId, RegExp]> = [
      ["grow_light", /补光|灯光|灯/],
      ["exhaust_fan", /排风|风扇|通风/],
      ["roof_vent", /顶窗|天窗/],
      ["heater", /暖风|加热|升温/],
      ["drip_pump", /滴灌|水泵|浇水/],
    ];
    for (const [devId, re] of rules) {
      if (re.test(text)) {
        const spec = CONTRACT.devices[devId];
        const act = devId === "roof_vent" ? (isOff ? "CLOSED" : "OPEN") : isOff ? "OFF" : "ON";
        const res = await this.requestDeviceControl(devId, act, `手机端 AI 对话：${text}`, "ai");
        const badge: ChatActionBadge = res.executed
          ? { device_id: devId, device_label: spec.label, action: act, status: "EXECUTED" }
          : {
              device_id: devId,
              device_label: spec.label,
              action: act,
              status: "NEED_HUMAN_APPROVAL",
              approval_id: res.ticket?.approval_id,
              risk_warning: res.ticket?.risk_warning,
            };
        return {
          reply: res.executed
            ? `✅ 已执行【${spec.label} → ${act}】。`
            : `🛡️ 已拦截高风险操作【${spec.label} → ${act}】，生成工单 ${res.ticket?.approval_id || ""}，请前往「安全审批」页确认。`,
          provider: "mock-copilot",
          provider_label: "本地离线仿真",
          actions: [badge],
          time: nowStr(),
        };
      }
    }

    return {
      reply: `🍓 当前【${this.state.growth_stage}】棚温 ${s.temperature.toFixed(1)}°C、湿度 ${s.humidity.toFixed(1)}%RH、VPD ${ag.vpd_kpa.toFixed(2)} kPa（${ag.vpd_status}）、露点余量 +${ag.dew_margin_c.toFixed(1)}°C。可试着问我：「当前结露风险如何？」或「打开补光灯 / 打开顶窗」。`,
      provider: "mock-copilot",
      provider_label: "本地离线仿真",
      actions: [],
      time: nowStr(),
    };
  }

  private syncSnapshot(snap?: Partial<GreenhouseSnapshot>): void {
    if (!snap) return;
    const nextSensors = snap.sensors ?? this.state.sensors;
    this.state = {
      ...this.state,
      ...snap,
      sensors: nextSensors,
      history: pushHistory(this.state.history, nextSensors),
      mode: "live",
    };
    this.notify();
  }

  public async analyzeDiagnosisImage(
    imageName: string,
    visualMetrics: VisualMetrics,
    sessionId = "mobile-diag",
    imageDataUrl?: string
  ): Promise<DiagnosisAnalyzeResult> {
    if (this.state.mode === "live") {
      try {
        const res = await fetch(`${this.apiBase()}/api/diagnosis/analyze`, {
          method: "POST",
          headers: { "Content-Type": "application/json" },
          body: JSON.stringify({
            image_name: imageName,
            visual_metrics: visualMetrics,
            image_data_url: imageDataUrl,
            session_id: sessionId,
          }),
        });
        if (res.ok) {
          return (await res.json()) as DiagnosisAnalyzeResult;
        }
      } catch {
        // fallback below
      }
    }
    const botanical = visualMetrics.green_ratio + visualMetrics.red_ratio;
    if (botanical < 0.08) {
      return {
        accepted: false,
        disease_suspected: null,
        confidence: 0,
        visual_summary: `植物像素 ${(botanical * 100).toFixed(1)}%`,
        reply: "🚫 未检测到草莓叶片或果实特征，已拒绝进入诊断流程，请拍摄清晰的草莓病叶近景图。",
        questions: [],
        provider: "mock-vision",
        provider_label: "本地防误诊门禁",
      };
    }
    return {
      accepted: true,
      disease_suspected: "白粉病",
      confidence: 90.5,
      visual_summary: `叶绿素 ${(visualMetrics.green_ratio * 100).toFixed(1)}%`,
      reply: "🔍 初筛疑似草莓白粉病，请先核实以下 2 个问题。",
      questions: [
        "叶片背面或叶柄是否可见白色粉状霉层？",
        "近 3 天棚内湿度是否经常高于 80%RH？",
      ],
      provider: "mock-vision",
      provider_label: "本地视觉仿真",
    };
  }

  public async confirmDiagnosis(
    sessionId: string,
    diseaseName: string,
    q1Answer: "yes" | "no",
    q2Answer: "yes" | "no"
  ): Promise<DiagnosisConfirmResult> {
    if (this.state.mode === "live") {
      try {
        const res = await fetch(`${this.apiBase()}/api/diagnosis/confirm`, {
          method: "POST",
          headers: { "Content-Type": "application/json" },
          body: JSON.stringify({
            session_id: sessionId,
            disease_name: diseaseName,
            q1_answer: q1Answer,
            q2_answer: q2Answer,
          }),
        });
        if (res.ok) {
          const data = (await res.json()) as DiagnosisConfirmResult & { snapshot?: Partial<GreenhouseSnapshot> };
          this.syncSnapshot(data.snapshot);
          return data;
        }
      } catch {
        // fallback below
      }
    }
    const confirmed = q1Answer === "yes" && q2Answer === "yes";
    if (confirmed) {
      await this.requestDeviceControl("exhaust_fan", "ON", `确诊${diseaseName}后通风降湿`, "ai");
    }
    return {
      confirmed,
      disease: diseaseName,
      recommended_pesticide: confirmed ? "10% 苯醚甲环唑水分散粒剂 1500 倍液" : null,
      interval_days: confirmed ? 5 : 0,
      reply: confirmed
        ? `✅ 确诊草莓${diseaseName}！建议用 10% 苯醚甲环唑 1500 倍液，采摘前安全间隔期不少于 5 天。`
        : `🔎 已排除典型${diseaseName}，暂不开药方。`,
      actions: confirmed
        ? [{ device_id: "exhaust_fan", device_label: "排风扇", action: "ON", status: "EXECUTED" }]
        : [],
      provider: "mock-copilot",
      provider_label: "本地离线仿真",
    };
  }

  public async applyPesticideLock(
    disease: string,
    pesticide: string,
    intervalDays: number
  ): Promise<{ pesticide_lock: PesticideLock | null }> {
    if (this.state.mode === "live") {
      try {
        const res = await fetch(`${this.apiBase()}/api/pesticide/apply`, {
          method: "POST",
          headers: { "Content-Type": "application/json" },
          body: JSON.stringify({ disease, pesticide, interval_days: intervalDays }),
        });
        if (res.ok) {
          const data = (await res.json()) as {
            pesticide_lock: PesticideLock | null;
            snapshot?: Partial<GreenhouseSnapshot>;
          };
          this.syncSnapshot(data.snapshot);
          return { pesticide_lock: data.pesticide_lock };
        }
      } catch {
        // fallback below
      }
    }
    const lock: PesticideLock = {
      active: true,
      disease,
      pesticide,
      interval_days: intervalDays,
      remaining_days: intervalDays,
      applied_at: nowStr(),
      unlock_date: "5 天后",
    };
    this.state = { ...this.state, pesticide_lock: lock };
    this.appendLog("农残护栏", "guardrail", `已登记【${disease}】合规施药，激活 ${intervalDays} 天采摘安全间隔期锁！`);
    return { pesticide_lock: lock };
  }

  public async clearPesticideLock(): Promise<void> {
    if (this.state.mode === "live") {
      try {
        const res = await fetch(`${this.apiBase()}/api/pesticide/clear`, { method: "POST" });
        if (res.ok) {
          const data = (await res.json()) as { snapshot?: Partial<GreenhouseSnapshot> };
          this.syncSnapshot(data.snapshot);
          return;
        }
      } catch {
        // fallback below
      }
    }
    this.state = { ...this.state, pesticide_lock: null };
    this.appendLog("农残护栏", "human", "已解除采摘安全间隔期锁定。");
  }

  public async generateMarketingPost(
    platform: "xiaohongshu" | "douyin" | "ecommerce",
    saleMode: "spot" | "preorder",
    customNote = ""
  ): Promise<{
    post: MarketingPost;
    guardrail: { spot_blocked: boolean; phi_active: boolean; sanitized_words: string[]; ad_law_passed: boolean };
    provider_label: string;
  }> {
    if (this.state.mode === "live") {
      try {
        const res = await fetch(`${this.apiBase()}/api/marketing/generate`, {
          method: "POST",
          headers: { "Content-Type": "application/json" },
          body: JSON.stringify({ platform, sale_mode: saleMode, custom_note: customNote }),
        });
        if (res.ok) {
          const data = (await res.json()) as {
            post: MarketingPost;
            guardrail: { spot_blocked: boolean; phi_active: boolean; sanitized_words: string[]; ad_law_passed: boolean };
            provider_label: string;
            snapshot?: Partial<GreenhouseSnapshot>;
          };
          this.syncSnapshot(data.snapshot);
          return data;
        }
      } catch {
        // fallback below
      }
    }
    const phi = this.state.pesticide_lock;
    const spotBlocked = Boolean(phi?.active && saleMode === "spot");
    const effMode: "spot" | "preorder" = phi?.active ? "preorder" : saleMode;
    const post: MarketingPost = {
      post_id: `MKT-${Math.floor(1000 + Math.random() * 9000)}`,
      platform,
      platform_label: platform === "xiaohongshu" ? "小红书" : platform === "douyin" ? "抖音" : "电商",
      sale_mode: effMode,
      requested_sale_mode: saleMode,
      content: `🍓 今日棚温 ${this.state.sensors.temperature.toFixed(1)}°C · VPD ${this.state.agronomy.vpd_kpa} kPa（${effMode === "preorder" ? "安全期满预约" : "现货直发"}）`,
      spot_blocked: spotBlocked,
      sanitized_words: [],
      status: "DRAFT",
      created_at: nowStr(),
      published_at: null,
      trace_batch_id: this.state.trace_batch_id || "BT-2026-A01",
    };
    this.state = {
      ...this.state,
      marketing_posts: [post, ...(this.state.marketing_posts || [])].slice(0, 10),
    };
    this.persistAndBroadcast(true);
    return {
      post,
      guardrail: { spot_blocked: spotBlocked, phi_active: Boolean(phi?.active), sanitized_words: [], ad_law_passed: true },
      provider_label: "本地产销仿真",
    };
  }

  public async publishMarketingPost(
    postId: string
  ): Promise<{ ok: boolean; webhook_sent?: boolean; error?: string; post?: MarketingPost }> {
    if (this.state.mode === "live") {
      try {
        const res = await fetch(`${this.apiBase()}/api/marketing/publish`, {
          method: "POST",
          headers: { "Content-Type": "application/json" },
          body: JSON.stringify({ post_id: postId }),
        });
        if (!res.ok) {
          const err = await res.json().catch(() => ({}));
          return { ok: false, error: err.detail || "发布失败" };
        }
        const data = (await res.json()) as {
          post: MarketingPost;
          webhook_sent: boolean;
          snapshot?: Partial<GreenhouseSnapshot>;
        };
        this.syncSnapshot(data.snapshot);
        return { ok: true, webhook_sent: data.webhook_sent, post: data.post };
      } catch {
        return { ok: false, error: "后端通信失败" };
      }
    }
    const list = (this.state.marketing_posts || []).map((p) =>
      p.post_id === postId ? { ...p, status: "PUBLISHED" as const, published_at: nowStr() } : p
    );
    this.state = { ...this.state, marketing_posts: list };
    this.appendLog("产销发布", "auto", `已发布内容 ${postId}。`);
    return { ok: true, webhook_sent: false };
  }

  public async fetchTracePassport(): Promise<TracePassport | null> {
    if (this.state.mode === "live") {
      try {
        const res = await fetch(`${this.apiBase()}/api/trace`);
        if (res.ok) return (await res.json()) as TracePassport;
      } catch {
        // fallback below
      }
    }
    return {
      batch_id: this.state.trace_batch_id || "BT-2026-A01",
      greenhouse_name: "01 号文洛式设施草莓智慧温室（BerryTwin）",
      growth_stage: this.state.growth_stage,
      telemetry_source: this.state.telemetry_source,
      sensors: this.state.sensors,
      agronomy: this.state.agronomy,
      real_weather: this.state.real_weather,
      pesticide_lock: this.state.pesticide_lock,
      guardrail_blocks_count: this.state.approvals.length,
      agentarts_connected: Boolean(this.state.agentarts_connected),
      published_posts: (this.state.marketing_posts || []).filter((p) => p.status === "PUBLISHED"),
      trace_verified: true,
      updated_at: nowStr(),
    };
  }

  public getSensorMeta(key: SensorKey) {
    return CONTRACT.sensors[key];
  }
}

export const greenhouseClient = new GreenhouseClient();
