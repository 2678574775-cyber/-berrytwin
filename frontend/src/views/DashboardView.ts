import { CameraPreset, GreenhouseScene } from "../scene/GreenhouseScene";
import { greenhouseClient } from "../services/greenhouseClient";
import {
  CONTRACT,
  DeviceId,
  GreenhouseSnapshot,
  GrowthStage,
  PresetId,
  RealRegionKey,
  SensorKey,
  STAGE_OPTIMAL_RANGES,
  WeatherMode,
} from "../types";

function buildSparklineSvg(values: number[], min: number, max: number, ok: boolean): string {
  const w = 268;
  const h = 28;
  const pts = values.length > 1 ? values : [min, max];
  const lo = Math.min(...pts, min);
  const hi = Math.max(...pts, max);
  const span = Math.max(1e-3, hi - lo);
  const coords = pts.map((v, idx) => {
    const x = (idx / Math.max(1, pts.length - 1)) * w;
    const y = h - 3 - ((v - lo) / span) * (h - 6);
    return `${x.toFixed(1)},${y.toFixed(1)}`;
  });
  const stroke = ok ? "#10b981" : "#f59e0b";
  const area = `0,${h} ${coords.join(" ")} ${w},${h}`;
  return `
    <svg class="sparkline-svg" viewBox="0 0 ${w} ${h}" preserveAspectRatio="none">
      <polygon points="${area}" fill="${stroke}" fill-opacity="0.16" />
      <polyline points="${coords.join(" ")}" fill="none" stroke="${stroke}" stroke-width="1.8" stroke-linecap="round" stroke-linejoin="round" />
    </svg>
  `;
}

export class DashboardView {
  private root: HTMLElement;
  private sceneEngine: GreenhouseScene | null = null;
  private unsub: (() => void) | null = null;
  private presentationMode = false;
  private labelsVisible = true;

  constructor(root: HTMLElement) {
    this.root = root;
    this.renderShell();
    this.bindEvents();

    const canvasHost = this.root.querySelector<HTMLElement>("#three-host");
    if (canvasHost) {
      this.sceneEngine = new GreenhouseScene(canvasHost, (status, msg) => {
        const badge = this.root.querySelector<HTMLElement>("#model-status");
        if (!badge) return;
        if (status === "loading") {
          badge.textContent = "⏳ 正在加载 3D 文洛温室模型 (2.03 MB)...";
          badge.className = "model-pill loading";
        } else if (status === "ready") {
          badge.textContent = "✓ 3D 数字孪生就绪";
          badge.className = "model-pill ready";
          window.setTimeout(() => badge.classList.add("fade"), 2000);
        } else {
          badge.textContent = msg || "模型加载失败";
          badge.className = "model-pill error";
        }
      });
    }

    this.unsub = greenhouseClient.subscribe((snap) => this.updateUI(snap));
  }

  private renderShell(): void {
    const sensorEntries = Object.entries(CONTRACT.sensors) as [
      SensorKey,
      (typeof CONTRACT.sensors)[SensorKey]
    ][];

    const stageOptions = CONTRACT.growth_stages
      .map((st) => `<option value="${st}">${st}</option>`)
      .join("");

    this.root.innerHTML = `
      <div class="dashboard-layout" id="dash-root">
        <div id="three-host" class="three-canvas-host"></div>

        <!-- Top Navigation Bar -->
        <header class="hud-topbar">
          <div class="brand-group">
            <div class="brand-logo">🍓</div>
            <div>
              <div class="brand-title">莓智控 BerryTwin</div>
              <div class="brand-sub">华为云 AgentArts · 设施草莓 3D 数字孪生中枢</div>
            </div>
          </div>

          <div class="topbar-controls">
            <label class="stage-picker">
              <span>生育期</span>
              <select id="stage-select">${stageOptions}</select>
            </label>

            <div class="preset-group">
              <button class="btn-chip" data-preset="act1_cold_wave">Act 1 寒潮</button>
              <button class="btn-chip" data-preset="act2_low_light_and_freeze_guardrail">Act 2 补光+护栏</button>
              <button class="btn-chip" data-preset="act3_powdery_mildew">Act 3 白粉病</button>
              <button class="btn-chip warn" data-preset="conflict_humid_cold" title="高湿 89% + 棚外寒潮 1.5°C 冲突考题">⚔️ 冲突考题</button>
              <button class="btn-chip ghost" id="btn-reset">复位</button>
            </div>

            <div class="real-weather-picker" title="接入 Open-Meteo 真实产区实时气象">
              <select id="region-select">
                <option value="dandong">📍 辽宁丹东</option>
                <option value="changfeng">📍 安徽长丰</option>
                <option value="wuhan">📍 湖北武汉</option>
                <option value="yantai">📍 山东烟台</option>
              </select>
              <button class="btn-chip" id="btn-sync-real">🌐 同步真实气象</button>
            </div>

            <div class="weather-group" title="上帝视角：切换外部气象并自动触发 AI 研判">
              <button class="w-btn" data-weather="sunny" title="晴朗">☀️</button>
              <button class="w-btn" data-weather="rainy" title="阴雨寡照">🌧️</button>
              <button class="w-btn" data-weather="snow" title="寒潮降雪">❄️</button>
              <button class="w-btn" data-weather="heatwave" title="突发高温">🔥</button>
              <button class="w-btn" data-weather="night" title="夜间">🌙</button>
            </div>

            <button class="btn-chip active-toggle" id="btn-autopilot">🤖 自动托管: 开</button>
            <button class="btn-chip active-toggle" id="btn-labels-toggle">🏷️ 3D标牌</button>
            <button class="btn-chip" id="btn-present">🎬 纯净演示</button>
            <button class="btn-primary" id="btn-ai-inspect">⚡ 立即巡检</button>
            <button class="btn-chip" id="btn-conn-modal">🔌 联调配置</button>
            <a class="btn-mobile-link" href="/mobile" target="_blank" rel="noopener">📱 手机 H5</a>
            <span id="conn-badge" class="status-pill mock">本地仿真</span>
          </div>
        </header>

        <!-- Compact strip shown only during Presentation Mode -->
        <div class="present-strip" id="present-strip">
          <span id="present-summary">现蕾开花期 · 21.5°C · 62%RH</span>
          <button class="btn-chip" id="btn-exit-present">退出纯净模式 (ESC)</button>
        </div>

        <!-- Pending Approval Alert Banner -->
        <div id="approval-banner" class="approval-banner hidden">
          <div class="banner-text" id="approval-banner-text"></div>
          <a class="banner-action" href="/mobile" target="_blank" rel="noopener">前往手机 H5 审批 →</a>
        </div>

        <div id="model-status" class="model-pill loading">正在初始化 3D 场景...</div>

        <!-- Left HUD: 5 Sensors + Sparklines + Agronomy & Energy Metrics -->
        <aside class="hud-panel left-panel">
          <div class="panel-header">
            <span>📡 棚内感知与趋势曲线</span>
            <span class="panel-tag" id="source-tag">仿真引擎</span>
          </div>
          <div class="agronomy-grid" id="agronomy-grid">
            <div class="agro-card">
              <span class="agro-k">VPD 蒸腾压差</span>
              <strong class="agro-v" id="agro-vpd">--</strong>
              <small class="agro-s" id="agro-vpd-s">--</small>
            </div>
            <div class="agro-card">
              <span class="agro-k">露点 / 结露余量</span>
              <strong class="agro-v" id="agro-dew">--</strong>
              <small class="agro-s" id="agro-dew-s">--</small>
            </div>
            <div class="agro-card">
              <span class="agro-k">DLI 日累积光量子</span>
              <strong class="agro-v" id="agro-dli">--</strong>
              <small class="agro-s" id="agro-dli-s">目标 14.0</small>
            </div>
            <div class="agro-card">
              <span class="agro-k">椰糠 EC / pH</span>
              <strong class="agro-v" id="agro-ecph">--</strong>
              <small class="agro-s" id="agro-power">功耗 -- kW</small>
            </div>
          </div>
          <div class="real-weather-banner hidden" id="real-weather-banner"></div>
          <div class="sensor-list" id="sensor-list">
            ${sensorEntries
              .map(
                ([key, meta]) => `
              <div class="sensor-card" data-sensor="${key}">
                <div class="sensor-row">
                  <span class="sensor-label">${meta.label}</span>
                  <span class="sensor-value"><strong id="val-${key}">--</strong> <small>${meta.unit}</small></span>
                </div>
                <div class="sensor-range-row">
                  <span class="range-hint" id="range-${key}">适宜区间 --</span>
                  <span class="state-dot" id="dot-${key}"></span>
                </div>
                <div class="sparkline-box" id="spark-${key}"></div>
                <input
                  type="range"
                  class="fault-slider"
                  data-slider="${key}"
                  min="${meta.min}"
                  max="${meta.max}"
                  step="${key === "light_intensity" || key === "co2" ? 100 : 0.5}"
                  value="${meta.default}"
                />
              </div>
            `
              )
              .join("")}
          </div>
        </aside>

        <!-- Right HUD: 5 Tiered Devices + AI & Guardrail Logs -->
        <aside class="hud-panel right-panel">
          <div class="panel-header">
            <span>⚙️ 硬件闭环与物理级护栏</span>
            <span class="panel-tag">MCP 5 设备</span>
          </div>

          <div class="device-section">
            <div class="section-caption low">低风险 · AI 可直接自动执行</div>
            <div class="device-grid">
              ${this.renderDeviceCard("grow_light")}
              ${this.renderDeviceCard("exhaust_fan")}
            </div>
          </div>

          <div class="device-section">
            <div class="section-caption high">高风险 · 物理级工单拦截（须手机 H5 审批）</div>
            <div class="device-grid">
              ${this.renderDeviceCard("roof_vent")}
              ${this.renderDeviceCard("drip_pump")}
              ${this.renderDeviceCard("heater")}
            </div>
          </div>

          <div class="panel-header log-header">
            <span>🧠 AgentArts 决策与拦截日志</span>
            <span class="panel-tag" id="pending-count-tag">0 待审批</span>
          </div>
          <div class="log-feed" id="log-feed"></div>
        </aside>

        <!-- Bottom Camera Preset Pill Bar -->
        <div class="camera-bar">
          <button class="cam-btn" data-cam="overview">🏞️ 山水全景</button>
          <button class="cam-btn active" data-cam="iso">🏛️ 温室近景</button>
          <button class="cam-btn" data-cam="interior">🍓 室内草莓槽</button>
          <button class="cam-btn" data-cam="roof">🪟 屋脊天窗</button>
          <button class="cam-btn" data-cam="utility">💧 风机与水泵</button>
        </div>

        <!-- P1-P2 Live Backend Config Modal -->
        <div id="conn-modal" class="modal-backdrop hidden">
          <div class="modal-card">
            <div class="modal-head">
              <h3>🔌 P1 后端与 MCP 联调配置</h3>
              <button class="modal-close" id="btn-close-modal">✕</button>
            </div>
            <p class="modal-desc">
              队友搭建好 <code>backend/</code>（FastAPI + MCP）后，在此输入后端地址即可切换为真实 WebSocket 联机；留空则使用默认本地代理 <code>http://localhost:8000</code>。
            </p>
            <label class="modal-field">
              <span>后端服务地址（需开启 CORS）</span>
              <input id="input-backend-url" type="text" placeholder="例如 http://192.168.1.25:8000 或留空用本地代理" />
            </label>
            <div id="modal-msg" class="modal-msg"></div>
            <div class="modal-actions">
              <button class="btn-chip" id="btn-to-mock">切回本地仿真</button>
              <button class="btn-primary" id="btn-connect-live">测试并连接实时后端</button>
            </div>
          </div>
        </div>
      </div>
    `;
  }

  private renderDeviceCard(id: DeviceId): string {
    const spec = CONTRACT.devices[id];
    const [onState, offState] = spec.allowed_states;
    const isHigh = spec.requires_human_approval;
    return `
      <div class="device-card ${isHigh ? "high-risk" : "low-risk"}" data-device="${id}">
        <div class="device-head">
          <span class="device-name">${spec.label}</span>
          <span class="device-state-badge" id="dev-badge-${id}">${spec.default_state}</span>
        </div>
        <div class="device-actions">
          <button class="dev-btn" data-dev="${id}" data-act="${onState}">
            ${isHigh ? "申请 " : ""}${onState}
          </button>
          <button class="dev-btn secondary" data-dev="${id}" data-act="${offState}">
            ${isHigh ? "申请 " : ""}${offState}
          </button>
        </div>
      </div>
    `;
  }

  private togglePresentation(force?: boolean): void {
    this.presentationMode = force !== undefined ? force : !this.presentationMode;
    this.root
      .querySelector("#dash-root")
      ?.classList.toggle("is-presenting", this.presentationMode);
  }

  private onKeyDown = (ev: KeyboardEvent): void => {
    if (ev.key === "Escape" && this.presentationMode) {
      this.togglePresentation(false);
    }
  };

  private bindEvents(): void {
    window.addEventListener("keydown", this.onKeyDown);

    const stageSel = this.root.querySelector<HTMLSelectElement>("#stage-select");
    stageSel?.addEventListener("change", () => {
      void greenhouseClient.setGrowthStage(stageSel.value as GrowthStage);
    });

    this.root.querySelectorAll<HTMLButtonElement>("[data-preset]").forEach((btn) => {
      btn.addEventListener("click", () => {
        const pid = btn.dataset.preset as PresetId;
        void greenhouseClient.applyPreset(pid);
      });
    });

    this.root.querySelectorAll<HTMLButtonElement>("[data-weather]").forEach((btn) => {
      btn.addEventListener("click", () => {
        void greenhouseClient.setWeatherMode(btn.dataset.weather as WeatherMode);
      });
    });

    this.root.querySelector("#btn-autopilot")?.addEventListener("click", () => {
      const next = !greenhouseClient.getSnapshot().ai_autopilot;
      void greenhouseClient.setAutopilot(next);
    });

    this.root.querySelector("#btn-sync-real")?.addEventListener("click", async (ev) => {
      const btn = ev.currentTarget as HTMLButtonElement;
      const sel = this.root.querySelector<HTMLSelectElement>("#region-select");
      const region = (sel?.value || "dandong") as RealRegionKey;
      btn.textContent = "⏳ 拉取中...";
      await greenhouseClient.syncRealWeather(region);
      btn.textContent = "🌐 同步真实气象";
    });

    this.root.querySelector("#btn-labels-toggle")?.addEventListener("click", (ev) => {
      this.labelsVisible = !this.labelsVisible;
      (ev.currentTarget as HTMLButtonElement).classList.toggle("active-toggle", this.labelsVisible);
      this.sceneEngine?.setLabelsVisible(this.labelsVisible);
      this.sceneEngine?.updateTelemetryOverlay(greenhouseClient.getSnapshot());
    });

    this.root.querySelector("#btn-present")?.addEventListener("click", () => {
      this.togglePresentation(true);
    });
    this.root.querySelector("#btn-exit-present")?.addEventListener("click", () => {
      this.togglePresentation(false);
    });

    this.root.querySelector("#btn-reset")?.addEventListener("click", () => {
      void greenhouseClient.resetState();
    });

    this.root.querySelector("#btn-ai-inspect")?.addEventListener("click", () => {
      void greenhouseClient.runAiInspection();
    });

    // Backend Connection Modal
    const modal = this.root.querySelector<HTMLElement>("#conn-modal");
    const urlInput = this.root.querySelector<HTMLInputElement>("#input-backend-url");
    const modalMsg = this.root.querySelector<HTMLElement>("#modal-msg");
    this.root.querySelector("#btn-conn-modal")?.addEventListener("click", () => {
      if (urlInput) urlInput.value = greenhouseClient.getSnapshot().backend_url;
      if (modalMsg) modalMsg.textContent = "";
      modal?.classList.remove("hidden");
    });
    this.root.querySelector("#btn-close-modal")?.addEventListener("click", () => {
      modal?.classList.add("hidden");
    });
    this.root.querySelector("#btn-to-mock")?.addEventListener("click", () => {
      greenhouseClient.disconnectToMock();
      if (modalMsg) modalMsg.textContent = "已切换为本地 1Hz 独立仿真模式。";
    });
    this.root.querySelector("#btn-connect-live")?.addEventListener("click", async () => {
      if (modalMsg) modalMsg.textContent = "正在探测 /api/health ...";
      const res = await greenhouseClient.connectLiveBackend(urlInput?.value || "");
      if (modalMsg) {
        modalMsg.textContent = res.message;
        modalMsg.className = `modal-msg ${res.ok ? "ok" : "err"}`;
      }
    });

    // Fault injection sliders
    this.root.querySelectorAll<HTMLInputElement>("[data-slider]").forEach((input) => {
      input.addEventListener("input", () => {
        const key = input.dataset.slider as SensorKey;
        const val = Number(input.value);
        void greenhouseClient.overrideSensors({ [key]: val });
      });
    });

    // Device control buttons
    this.root.querySelectorAll<HTMLButtonElement>("[data-dev]").forEach((btn) => {
      btn.addEventListener("click", () => {
        const devId = btn.dataset.dev as DeviceId;
        const act = btn.dataset.act || "ON";
        const spec = CONTRACT.devices[devId];
        const reason = `监控大屏发起【${spec.label} → ${act}】控制请求`;
        void greenhouseClient.requestDeviceControl(devId, act, reason, "manual");
      });
    });

    // Camera preset buttons
    this.root.querySelectorAll<HTMLButtonElement>("[data-cam]").forEach((btn) => {
      btn.addEventListener("click", () => {
        this.root.querySelectorAll(".cam-btn").forEach((b) => b.classList.remove("active"));
        btn.classList.add("active");
        const cam = btn.dataset.cam as CameraPreset;
        this.sceneEngine?.setCameraPreset(cam);
      });
    });
  }

  private updateUI(snap: GreenhouseSnapshot): void {
    this.sceneEngine?.updateTelemetryOverlay(snap);

    const stageSel = this.root.querySelector<HTMLSelectElement>("#stage-select");
    if (stageSel && stageSel.value !== snap.growth_stage) {
      stageSel.value = snap.growth_stage;
    }

    const presentSummary = this.root.querySelector<HTMLElement>("#present-summary");
    if (presentSummary) {
      presentSummary.textContent = `${snap.growth_stage} · ${snap.sensors.temperature.toFixed(1)}°C · ${snap.sensors.humidity.toFixed(0)}%RH · ${Math.round(snap.sensors.light_intensity)} Lux`;
    }

    this.root.querySelectorAll<HTMLButtonElement>("[data-weather]").forEach((btn) => {
      btn.classList.toggle("active", btn.dataset.weather === snap.weather_mode);
    });

    const autoBtn = this.root.querySelector<HTMLButtonElement>("#btn-autopilot");
    if (autoBtn) {
      autoBtn.textContent = snap.ai_autopilot ? "🤖 自动托管: 开" : "🤖 自动托管: 关";
      autoBtn.classList.toggle("active-toggle", snap.ai_autopilot);
    }

    const srcTag = this.root.querySelector<HTMLElement>("#source-tag");
    if (srcTag) {
      srcTag.textContent = snap.telemetry_source === "hardware" ? `🔌 真机:${snap.hardware_source_id || "ESP32"}` : "仿真+热力学";
      srcTag.className = snap.telemetry_source === "hardware" ? "panel-tag ok" : "panel-tag";
    }

    const ag = snap.agronomy;
    if (ag) {
      const vpdEl = this.root.querySelector<HTMLElement>("#agro-vpd");
      const vpdSEl = this.root.querySelector<HTMLElement>("#agro-vpd-s");
      const dewEl = this.root.querySelector<HTMLElement>("#agro-dew");
      const dewSEl = this.root.querySelector<HTMLElement>("#agro-dew-s");
      const dliEl = this.root.querySelector<HTMLElement>("#agro-dli");
      const dliSEl = this.root.querySelector<HTMLElement>("#agro-dli-s");
      const ecphEl = this.root.querySelector<HTMLElement>("#agro-ecph");
      const pwrEl = this.root.querySelector<HTMLElement>("#agro-power");

      if (vpdEl) vpdEl.textContent = `${ag.vpd_kpa.toFixed(2)} kPa`;
      if (vpdSEl) {
        vpdSEl.textContent = ag.vpd_status;
        vpdSEl.className = `agro-s ${ag.vpd_status === "理想区间" ? "ok" : "warn"}`;
      }
      if (dewEl) dewEl.textContent = `${ag.dew_point_c.toFixed(1)}°C / +${ag.dew_margin_c.toFixed(1)}°C`;
      if (dewSEl) {
        dewSEl.textContent = `结露：${ag.condensation_risk}`;
        dewSEl.className = `agro-s ${ag.condensation_risk === "安全" ? "ok" : "warn"}`;
      }
      if (dliEl) dliEl.textContent = `${ag.dli_mol.toFixed(1)} mol`;
      if (dliSEl) dliSEl.textContent = `达标 ${ag.dli_progress_pct.toFixed(0)}%`;
      if (ecphEl) ecphEl.textContent = `${ag.ec_ms.toFixed(2)} / ${ag.ph.toFixed(1)}`;
      if (pwrEl) pwrEl.textContent = `⚡ ${ag.power_kw.toFixed(2)}kW · ¥${ag.daily_cost_cny.toFixed(2)}`;
    }

    const rwEl = this.root.querySelector<HTMLElement>("#real-weather-banner");
    if (rwEl) {
      if (snap.real_weather) {
        rwEl.classList.remove("hidden");
        rwEl.textContent = snap.real_weather.summary;
      } else {
        rwEl.classList.add("hidden");
      }
    }

    const conn = this.root.querySelector<HTMLElement>("#conn-badge");
    if (conn) {
      conn.textContent = snap.mode === "live" ? "● 后端实时联机" : "● 本地仿真引擎";
      conn.className = `status-pill ${snap.mode}`;
    }

    const pending = snap.approvals.filter((a) => a.status === "PENDING");
    const banner = this.root.querySelector<HTMLElement>("#approval-banner");
    const bannerText = this.root.querySelector<HTMLElement>("#approval-banner-text");
    const pendingTag = this.root.querySelector<HTMLElement>("#pending-count-tag");
    if (pendingTag) {
      pendingTag.textContent = `${pending.length} 待审批`;
      pendingTag.className = pending.length > 0 ? "panel-tag danger" : "panel-tag";
    }
    if (banner && bannerText) {
      if (pending.length > 0) {
        const top = pending[0];
        banner.classList.remove("hidden");
        bannerText.textContent = `🚨 物理安全护栏拦截 [${top.approval_id}]：${top.risk_warning}`;
      } else {
        banner.classList.add("hidden");
      }
    }

    const ranges = STAGE_OPTIMAL_RANGES[snap.growth_stage] ?? STAGE_OPTIMAL_RANGES["现蕾开花期"];
    (Object.keys(CONTRACT.sensors) as SensorKey[]).forEach((key) => {
      const val = snap.sensors[key];
      const valEl = this.root.querySelector<HTMLElement>(`#val-${key}`);
      const rangeEl = this.root.querySelector<HTMLElement>(`#range-${key}`);
      const dotEl = this.root.querySelector<HTMLElement>(`#dot-${key}`);
      const sparkEl = this.root.querySelector<HTMLElement>(`#spark-${key}`);
      const sliderEl = this.root.querySelector<HTMLInputElement>(`[data-slider="${key}"]`);
      const [lo, hi] = ranges[key];
      const ok = val >= lo && val <= hi;

      if (valEl) {
        valEl.textContent =
          key === "light_intensity" || key === "co2" ? String(Math.round(val)) : val.toFixed(1);
      }
      if (rangeEl) rangeEl.textContent = `适宜 ${lo}~${hi}`;
      if (dotEl) dotEl.className = `state-dot ${ok ? "ok" : "warn"}`;
      if (sparkEl) {
        sparkEl.innerHTML = buildSparklineSvg(snap.history[key], lo, hi, ok);
      }
      if (sliderEl && document.activeElement !== sliderEl) {
        sliderEl.value = String(val);
      }
    });

    (Object.keys(CONTRACT.devices) as DeviceId[]).forEach((devId) => {
      const st = snap.devices[devId];
      const badge = this.root.querySelector<HTMLElement>(`#dev-badge-${devId}`);
      const card = this.root.querySelector<HTMLElement>(`[data-device="${devId}"]`);
      const active = st === "ON" || st === "OPEN";
      if (badge) {
        badge.textContent = st;
        badge.className = `device-state-badge ${active ? "active" : ""}`;
      }
      if (card) {
        card.classList.toggle("is-active", active);
      }
    });

    const logFeed = this.root.querySelector<HTMLElement>("#log-feed");
    if (logFeed) {
      logFeed.innerHTML = snap.logs
        .slice(0, 18)
        .map(
          (l) => `
          <div class="log-item ${l.level}">
            <div class="log-meta"><span class="log-tag">${l.tag}</span><span>${l.time}</span></div>
            <div class="log-msg">${l.message}</div>
          </div>
        `
        )
        .join("");
    }
  }

  public destroy(): void {
    window.removeEventListener("keydown", this.onKeyDown);
    this.unsub?.();
    this.sceneEngine?.dispose();
  }
}
